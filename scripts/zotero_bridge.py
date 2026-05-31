"""Zotero Bridge — Query Zotero library and insert references into Word documents.

Requirements:
  pip install pyzotero

Usage:
  # 1. Install pyzotero
  pip install pyzotero

  # 2. List your Zotero library collections
  py scripts/zotero_bridge.py list --api-key YOUR_KEY --user-id USER_ID

  # 3. Search items in your library
  py scripts/zotero_bridge.py search --api-key YOUR_KEY --user-id USER_ID --query "machine learning"

  # 4. Generate formatted references from Zotero items
  py scripts/zotero_bridge.py generate --api-key YOUR_KEY --user-id USER_ID \
      --collection "paper_refs" --format gbt7714 --output refs.docx

  # 5. Insert into paper (full pipeline)
  py scripts/zotero_bridge.py insert --api-key YOUR_KEY --user-id USER_ID \
      --input paper.docx --collection "paper_refs" --format gbt7714

How to get your API key:
  1. Go to https://www.zotero.org/settings/keys
  2. Create a new API key
  3. Copy the key (long hex string)

How to find your User ID:
  1. Go to https://www.zotero.org/settings/keys
  2. Your user ID is shown at the top of the page (a number, e.g. 123456)
"""
import sys, os, json, tempfile, argparse
from pathlib import Path

# Add parent to path for insert_refs imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


def get_zotero_client(api_key, user_id):
    """Initialize Zotero client."""
    try:
        from pyzotero import zotero
    except ImportError:
        print("Please install pyzotero: pip install pyzotero")
        sys.exit(1)
    return zotero.Zotero(user_id, "user", api_key)


def list_collections(api_key, user_id):
    """List all collections in the Zotero library."""
    zot = get_zotero_client(api_key, user_id)
    cols = zot.collections()
    print("Zotero Collections:")
    print("=" * 60)
    if not cols:
        print("  (no collections found)")
    for c in cols:
        data = c.get("data", {})
        name = data.get("name", "?")
        key = data.get("key", "?")
        # Count items in this collection
        try:
            items = zot.collection_items(key)
            count = len(items) if items else 0
        except:
            count = "?"
        print("  [%s] %s (%s items)" % (key[:8], name, count))
    return cols


def search_items(api_key, user_id, query=None, collection=None, limit=20, fmt="text"):
    """Search Zotero library for items."""
    zot = get_zotero_client(api_key, user_id)
    
    if collection:
        items = zot.collection_items(collection, limit=limit)
    elif query:
        items = zot.items(q=query, limit=limit)
    else:
        items = zot.items(limit=limit, itemType="-attachment -note")
    
    if fmt == "json":
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return items
    
    print("Zotero Items:")
    print("=" * 80)
    for i, item in enumerate(items):
        data = item.get("data", {})
        key = data.get("key", "?")[:8]
        title = data.get("title", "(no title)")[:60]
        date = data.get("date", "?")
        creators = data.get("creators", [])
        author = ""
        if creators:
            for c in creators[:3]:
                fn = c.get("firstName", "")
                ln = c.get("lastName", "")
                author += "%s %s, " % (fn, ln)
            author = author.rstrip(", ")
        item_type = data.get("itemType", "?")
        print("  [%s] %s" % (key, title))
        print("        %s | %s | %s" % (author[:40], date, item_type))
        print()
    
    print("Total: %d items" % len(items))
    return items


def generate_references(api_key, user_id, collection=None, ref_keys=None, 
                         output=None, fmt="gbt7714", style=None):
    """Generate formatted references from Zotero items and save as .docx."""
    zot = get_zotero_client(api_key, user_id)
    
    # Get items
    if collection:
        items = zot.collection_items(collection)
    elif ref_keys:
        items = [zot.item(k) for k in ref_keys]
    else:
        items = zot.items(limit=50, itemType="-attachment -note")
    
    if not items:
        print("No items found")
        return
    
    print("Found %d items" % len(items))
    
    # Try Better BibTeX export if available
    try:
        bibtex = zot.bibliography(items, "bibtex")
        print("Got BibTeX export (%d chars)" % len(bibtex))
        if output:
            with open(output.replace(".docx", ".bib"), "w", encoding="utf-8") as f:
                f.write(bibtex)
            print("Saved BibTeX to", output.replace(".docx", ".bib"))
    except Exception as e:
        print("BibTeX export error:", e)
        bibtex = None
    
    # Generate formatted references as text
    try:
        csl_format = fmt if not style else style
        csl_map = {
            "gbt7714": "chinese-gb7714-2005-numeric",
            "ieee": "ieee",
            "apa7": "apa",
            "apa": "apa",
        }
        format_name = csl_map.get(csl_format, csl_format)
        
        formatted = zot.bibliography(items, "formatted", csl=format_name)
        print("Got formatted references (%d chars)" % len(formatted))
        
        if output:
            # Save as .txt too
            txt_path = output.replace(".docx", ".txt")
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(formatted)
            print("Saved formatted refs to", txt_path)
        
        return formatted
    except Exception as e:
        print("Formatted export error:", e)
        return None


def insert_into_paper(api_key, user_id, input_docx, collection=None, ref_keys=None,
                      fmt="gbt7714", output=None):
    """Generate references from Zotero and insert into paper."""
    # First generate the reference text
    ref_text = generate_references(api_key, user_id, collection, ref_keys, 
                                    fmt=fmt)
    if not ref_text:
        print("Failed to generate references")
        return
    
    # Save to temp file
    tmp_txt = os.path.join(tempfile.gettempdir(), "zotero_refs.txt")
    with open(tmp_txt, "w", encoding="utf-8") as f:
        f.write(ref_text)
    
    print("\nGenerated references (%d characters)" % len(ref_text))
    print("=" * 60)
    print(ref_text[:2000])
    print("=" * 60)
    
    # Now use insert_refs.py to process the document
    print("\n--- Insert references document ---")
    print("The reference text has been saved to:", tmp_txt)
    print("\nNext steps:")
    print("1. Open the reference text and format as needed")
    print("2. Insert into your paper's reference section")
    print("3. Run citation processing:")
    print("   py scripts/insert_refs.py --input %s --format %s analyze" % (input_docx, fmt))
    print("   py scripts/insert_refs.py --input %s --format %s fix" % (input_docx, fmt))


def main():
    parser = argparse.ArgumentParser(
        description="Zotero Bridge — query Zotero and insert references into Word",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__)
    
    parser.add_argument("--api-key", help="Zotero API key (from zotero.org/settings/keys)")
    parser.add_argument("--user-id", help="Zotero user ID (a number)")
    parser.add_argument("--config", help="Config file with api_key and user_id")
    
    sub = parser.add_subparsers(dest="command", help="Command")
    
    # list
    sub.add_parser("list", help="List Zotero collections")
    
    # search
    p_search = sub.add_parser("search", help="Search Zotero items")
    p_search.add_argument("--query", help="Search query")
    p_search.add_argument("--collection", help="Collection key")
    p_search.add_argument("--limit", type=int, default=20)
    p_search.add_argument("--json", action="store_true", help="JSON output")
    
    # generate
    p_gen = sub.add_parser("generate", help="Generate formatted references")
    p_gen.add_argument("--collection", help="Collection key")
    p_gen.add_argument("--keys", nargs="+", help="Item keys")
    p_gen.add_argument("--format", default="gbt7714", 
                       choices=["gbt7714", "ieee", "apa7", "apa", "chicago"])
    p_gen.add_argument("--output", help="Output .docx path")
    
    # insert
    p_ins = sub.add_parser("insert", help="Full pipeline: generate + insert")
    p_ins.add_argument("--input", required=True, help="Input .docx paper")
    p_ins.add_argument("--output", help="Output .docx path")
    p_ins.add_argument("--collection", help="Zotero collection key")
    p_ins.add_argument("--keys", nargs="+", help="Item keys")
    p_ins.add_argument("--format", default="gbt7714",
                       choices=["gbt7714", "ieee", "apa7", "apa", "chicago"])
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Load config or args
    api_key = args.api_key
    user_id = args.user_id
    
    if args.config and os.path.exists(args.config):
        import configparser
        cfg = configparser.ConfigParser()
        cfg.read(args.config)
        if "zotero" in cfg:
            api_key = api_key or cfg["zotero"].get("api_key")
            user_id = user_id or cfg["zotero"].get("user_id")
    
    if not api_key or not user_id:
        print("Error: Both --api-key and --user-id are required.")
        print("  Get them from https://www.zotero.org/settings/keys")
        print("  Or create a config file and use --config <path>")
        return
    
    if args.command == "list":
        list_collections(api_key, user_id)
    elif args.command == "search":
        search_items(api_key, user_id, args.query, args.collection, args.limit,
                     "json" if args.json else "text")
    elif args.command == "generate":
        generate_references(api_key, user_id, args.collection, args.keys,
                           args.output, args.format)
    elif args.command == "insert":
        insert_into_paper(api_key, user_id, args.input, args.collection, 
                         args.keys, args.format, args.output)


if __name__ == "__main__":
    main()
