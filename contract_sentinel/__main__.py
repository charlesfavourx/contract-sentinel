import argparse
import json
import sys
from pathlib import Path
from .engine import compare, SpecError

def main(argv=None):
    parser = argparse.ArgumentParser(description='Detect OpenAPI 3.0 JSON compatibility regressions')
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    parser.add_argument('--format', choices=['text','json','markdown'], default='text')
    parser.add_argument('--fail-on', choices=['breaking','review','none'], default='breaking')
    args = parser.parse_args(argv)
    try:
        findings = compare(json.loads(args.before.read_text()), json.loads(args.after.read_text()))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        print('Invalid specification: '+str(error), file=sys.stderr)
        return 2
    if args.format == 'json':
        print(json.dumps({'findings':[f.to_dict() for f in findings], 'breaking':sum(f.severity == 'breaking' for f in findings)}, indent=2))
    elif args.format == 'markdown':
        print('# API compatibility report\n')
        for f in findings:
            print(f'- **{f.severity.upper()}** `{f.code}` at `{f.location.replace(chr(96), chr(39))}`: {f.message}')
        if not findings: print('No incompatibilities detected by supported checks.')
    else:
        for f in findings: print(f'{f.severity.upper():8} {f.code}: {f.location}: {f.message}')
        print(f'{len(findings)} findings')
    return int(args.fail_on != 'none' and any(f.severity == 'breaking' or args.fail_on == 'review' for f in findings))

if __name__ == '__main__':
    sys.exit(main())
