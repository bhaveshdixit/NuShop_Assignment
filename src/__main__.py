import argparse
import json
import sys
from .assistant import handle
from .config import connect
from .presentation import load_assistant_config, present_json, render

def main():
    parser = argparse.ArgumentParser(description='Search NuShop or ask a store policy question.')
    parser.add_argument('message',help='One shopper message')
    parser.add_argument('--json',action='store_true',help='Print structured JSON')
    args = parser.parse_args()
    try:
        config = load_assistant_config()
        with connect() as conn:
            result = handle(conn,args.message)
        if args.json:
            print(json.dumps(present_json(result, config),ensure_ascii=False,indent=2))
        else:
            print(render(result, config))
    except Exception as exc:
        print(f'Unable to answer: {exc}',file=sys.stderr); sys.exit(1)
if __name__ == '__main__': main()
