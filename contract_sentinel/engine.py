from dataclasses import dataclass, asdict
from typing import Any

class SpecError(ValueError):
    pass

@dataclass(frozen=True, order=True)
class Finding:
    severity: str
    code: str
    location: str
    message: str
    def to_dict(self):
        return asdict(self)

METHODS = {'get','post','put','patch','delete','options','head','trace'}

def validate(spec):
    if not isinstance(spec, dict) or not str(spec.get('openapi', '')).startswith('3.0.'):
        raise SpecError('Expected an OpenAPI 3.0.x JSON document')
    if not isinstance(spec.get('paths'), dict):
        raise SpecError('paths must be an object')
    def walk(value, seen):
        if isinstance(value, list):
            for item in value: walk(item, seen)
        elif isinstance(value, dict):
            if '$ref' in value:
                ref = value['$ref']
                if not isinstance(ref, str) or not ref.startswith('#/'):
                    raise SpecError('Only local JSON Pointer references are supported')
                target = spec
                try:
                    for part in ref[2:].split('/'):
                        target = target[part.replace('~1','/').replace('~0','~')]
                except (KeyError, TypeError):
                    raise SpecError('Unresolved reference: ' + ref)
                if ref not in seen: walk(target, seen | {ref})
            for key, item in value.items():
                if key != '$ref': walk(item, seen)
    walk(spec, set())

def resolve(value, spec):
    seen = set()
    while isinstance(value, dict) and '$ref' in value:
        ref = value['$ref']
        if ref in seen: raise SpecError('Cyclic reference alias: ' + ref)
        seen.add(ref)
        value = spec
        for part in ref[2:].split('/'):
            value = value[part.replace('~1','/').replace('~0','~')]
    return value

def compare(before: dict, after: dict):
    """Compare producer responses and consumer requests in opposite directions."""
    validate(before); validate(after)
    findings = []
    def add(code, loc, message, severity='breaking'):
        findings.append(Finding(severity, code, loc, message))
    def schema(old, new, loc, direction, active=frozenset()):
        pair = (id(old), id(new), direction)
        if pair in active: return
        active = active | {pair}
        old = resolve(old, before); new = resolve(new, after)
        if not isinstance(old, dict) or not isinstance(new, dict):
            raise SpecError('Schemas must be objects')
        if old.get('type') != new.get('type'):
            add('schema.type', loc, f"Type changed: {old.get('type')} → {new.get('type')}")
        if old.get('format') != new.get('format'):
            add('schema.format', loc, 'Format changed; review serialization compatibility', 'review')
        if old.get('nullable', False) != new.get('nullable', False):
            if (direction == 'request' and old.get('nullable')) or (direction == 'response' and new.get('nullable')):
                add('schema.nullable', loc, 'Nullability violates the previous contract')
        oe, ne = old.get('enum'), new.get('enum')
        if direction == 'request' and ne is not None and (oe is None or any(x not in ne for x in oe)):
            add('schema.enum', loc, 'Request enum accepts fewer values')
        if direction == 'response' and oe is not None and (ne is None or any(x not in oe for x in ne)):
            add('schema.enum', loc, 'Response enum may emit new values')
        for key in ('minimum','minLength','minItems','maximum','maxLength','maxItems'):
            a, b = old.get(key), new.get(key)
            lower = key.startswith('min')
            if direction == 'request':
                bad = b is not None and (a is None or (b > a if lower else b < a))
            else:
                bad = a is not None and (b is None or (b < a if lower else b > a))
            if bad: add('schema.bound', loc + '/' + key, 'Constraint changed incompatibly')
        op, np = old.get('properties', {}), new.get('properties', {})
        required_old, required_new = set(old.get('required', [])), set(new.get('required', []))
        if direction == 'request':
            for name in sorted(required_new - required_old): add('request.required', loc+'/'+name, 'New required input property')
            if old.get('additionalProperties', True) is not False and new.get('additionalProperties', True) is False:
                add('request.additional_properties', loc, 'Additional input properties are now rejected')
        else:
            for name in sorted(required_old - required_new): add('response.required', loc+'/'+name, 'Response property is no longer guaranteed')
            for name in sorted(op.keys() - np.keys()): add('response.property_removed', loc+'/'+name, 'Response property removed')
        for name in sorted(op.keys() & np.keys()):
            schema(op[name], np[name], loc+'/'+name, direction, active)
        if 'items' in old and 'items' in new: schema(old['items'], new['items'], loc+'/items', direction, active)
        for key in ('oneOf','anyOf','allOf','not','pattern','additionalProperties','discriminator','readOnly','writeOnly','exclusiveMinimum','exclusiveMaximum','multipleOf','uniqueItems'):
            if old.get(key) != new.get(key): add('schema.manual_review', loc+'/'+key, 'Changed schema semantics require manual review', 'review')
    def content(old, new, loc, direction):
        for media in sorted(old.keys() - new.keys()):
            add('media.removed', loc+'/'+media, 'Previously supported media type removed')
        if direction == 'response':
            for media in sorted(new.keys() - old.keys()): add('media.added', loc+'/'+media, 'New response media type requires review', 'review')
        for media in sorted(old.keys() & new.keys()):
            schema(old[media].get('schema', {}), new[media].get('schema', {}), loc+'/'+media, direction)
    def params(pathitem, operation, spec):
        result = {}
        for item in pathitem.get('parameters', []) + operation.get('parameters', []):
            item = resolve(item, spec)
            result[(item['in'], item['name'])] = item
        return result
    for path, oldpath in sorted(before['paths'].items()):
        oldpath = resolve(oldpath, before)
        newpath = resolve(after['paths'].get(path, {}), after)
        for method in sorted(METHODS & oldpath.keys()):
            loc = method.upper()+' '+path
            if method not in newpath:
                add('operation.removed', loc, 'Operation removed'); continue
            old, new = oldpath[method], newpath[method]
            os = old.get('security', before.get('security', []))
            ns = new.get('security', after.get('security', []))
            if os != ns: add('security.changed', loc, 'Authentication requirements changed', 'review')
            a, b = params(oldpath, old, before), params(newpath, new, after)
            for key in sorted(b.keys() - a.keys()):
                if b[key].get('required'): add('parameter.required', loc+'/'+str(key), 'New required parameter')
            for key in sorted(a.keys() - b.keys()): add('parameter.removed', loc+'/'+str(key), 'Parameter removed; server behavior requires review', 'review')
            for key in sorted(a.keys() & b.keys()):
                if b[key].get('required') and not a[key].get('required'): add('parameter.required', loc+'/'+str(key), 'Parameter became required')
                schema(a[key].get('schema', {}), b[key].get('schema', {}), loc+'/'+str(key), 'request')
                for setting in ('style','explode','allowReserved'):
                    if a[key].get(setting) != b[key].get(setting): add('parameter.encoding', loc+'/'+str(key), 'Parameter encoding changed', 'review')
            rb_old, rb_new = resolve(old.get('requestBody', {}), before), resolve(new.get('requestBody', {}), after)
            if rb_new.get('required') and not rb_old.get('required'): add('body.required', loc, 'Request body became required')
            content(rb_old.get('content', {}), rb_new.get('content', {}), loc+'/request', 'request')
            ro, rn = old.get('responses', {}), new.get('responses', {})
            for status in sorted(ro.keys() - rn.keys()): add('response.removed', loc+'/'+status, 'Response status removed', 'review')
            for status in sorted(rn.keys() - ro.keys()): add('response.added', loc+'/'+status, 'New response status requires client handling', 'review')
            for status in sorted(ro.keys() & rn.keys()):
                content(resolve(ro[status], before).get('content', {}), resolve(rn[status], after).get('content', {}), loc+'/'+status, 'response')
    return sorted(set(findings))
