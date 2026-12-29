"""EvidenceBinder: sort accreditation documents against your list of standards and show the gaps."""
import argparse
import hashlib
import re
import shutil
import sys
from datetime import date
from pathlib import Path

import binder
import doctext
import localmodel
from common import clean, load_json, open_file, safe_console, save_json, write_csv

NOTICE = ("This lists which documents a reviewer linked to each standard. It does not judge whether they are "
          "sufficient, current or genuine, and it is not a statement of compliance.")


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while block := file.read(1_000_000):
            digest.update(block)
    return digest.hexdigest()


def scan(folder, standards, store, model=None, embed=localmodel.embed):
    """Read the folder and suggest links. Decisions are kept while a file stays the same."""
    folder = Path(folder).resolve()
    old = store.get("documents", {})
    documents, texts = {}, {}
    for path in doctext.files_in(folder):
        name = path.relative_to(folder).as_posix()
        try:
            digest = file_hash(path)
        except OSError as error:
            digest, text, note = "", "", f"could not be read: {error}"
        else:
            text, note = doctext.extract(path)
        before = old.get(name, {})
        same = digest and before.get("sha256") == digest
        documents[name] = {"sha256": digest, "note": note, "suggestions": [],
                           "decision": before.get("decision") if same else None,
                           "changed": bool(before.get("decision") is not None and not same)}
        if text:
            texts[name] = doctext.chunks(text)
    for name, suggestions in binder.suggest(standards, texts).items():
        documents[name]["suggestions"] = suggestions
    if model:
        wanted = embed(model, [binder.standard_text(s) for s in standards])
        for name, passages in texts.items():
            documents[name]["suggestions"] += binder.suggest_by_meaning(
                standards, passages, wanted, lambda batch: embed(model, batch))
            if len(passages) > binder.MODEL_PASSAGES:
                more = f"the model saw only the first {binder.MODEL_PASSAGES} passages"
                documents[name]["note"] = "; ".join(filter(None, [documents[name]["note"], more]))
    store.update(folder=str(folder), standards=standards, documents=documents)
    return store


def review(store, ask=input, show=lambda path: open_file(path, doctext.SUPPORTED), save=lambda: None, again=False):
    standards = store["standards"]
    waiting = [(n, d) for n, d in store["documents"].items() if again or d["decision"] is None]
    print(f"{len(waiting)} document(s) to sort.")
    print("Type the IDs it is evidence for (1.1, 2.3), a = accept the suggestions, none, s = skip, "
          "l = list standards, o = open, q = stop.")
    titles = {s["id"]: s["text"] for s in standards}
    for name, document in waiting:
        print(f"\n== {clean(name)}")
        if document["changed"]:
            print("  ! this file changed after it was sorted; decide again")
        if document["note"]:
            print(f"  ! {clean(document['note'])}")
        if document["decision"] is not None:
            print(f"  now: {', '.join(document['decision']) or 'none'}")
        suggested = []
        for s in document["suggestions"]:
            if s["id"] not in titles:
                continue
            suggested += [] if s["id"] in suggested else [s["id"]]
            why = "words: " + ", ".join(s["words"]) if s["words"] else f"meaning {s['score']:.2f} (local model)"
            print(f"  suggestion {clean(s['id'])}: {clean(titles[s['id']])[:80]}\n     {clean(why)}"
                  f"\n     \"{clean(s['snippet'])}\"")
        if not suggested:
            print("  no suggestion")
        while True:
            typed = ask("  evidence for: ").strip()
            command = typed.lower()
            if command == "q":
                return
            if command == "s":
                break
            if command == "o":
                show(Path(store["folder"]) / name)
                continue
            if command == "l":
                for identifier, title in titles.items():
                    print(f"  {clean(identifier)}: {clean(title)}")
                continue
            if command == "none":
                chosen = []
            elif command == "a" and suggested:
                chosen = suggested
            else:
                chosen, unknown = binder.parse_choice(typed, standards)
                if unknown or not chosen:
                    print(f"  Not understood: {clean(', '.join(unknown) or 'nothing typed')}")
                    continue
            document.update(decision=chosen, changed=False)
            save()
            break


def current(store):
    """Split documents into confirmed and unchanged, stale, unsorted and unreadable."""
    linked, stale, unsorted, unreadable = {}, [], [], []
    for name, document in store["documents"].items():
        path = Path(store["folder"]) / name
        if document["note"] and not document["suggestions"]:
            unreadable.append((name, document["note"]))
        if document["decision"] is None:
            unsorted.append(name)
        elif not path.is_file() or file_hash(path) != document["sha256"]:
            stale.append(name)
        else:
            linked[name] = document["decision"]
    return linked, stale, unsorted, unreadable


def report_text(store):
    linked, stale, unsorted, unreadable = current(store)
    by_standard = {s["id"]: [n for n, ids in linked.items() if s["id"] in ids] for s in store["standards"]}
    gaps = [s for s in store["standards"] if not by_standard[s["id"]]]
    out = [f"Evidence list, {date.today().isoformat()}", NOTICE, "",
           f"GAPS: {len(gaps)} of {len(store['standards'])} standards have no confirmed document"]
    out += [f"  {s['id']}: {s['text']}" for s in gaps]
    out += ["", "CONFIRMED BY A REVIEWER"]
    for standard in store["standards"]:
        if by_standard[standard["id"]]:
            out.append(f"  {standard['id']}: {standard['text']}")
            out += [f"    - {name}" for name in by_standard[standard["id"]]]
    for title, names in (("CHANGED OR MISSING SINCE SORTING (not counted; scan again)", stale),
                         ("NOT SORTED YET (not counted)", unsorted)):
        if names:
            out += ["", title] + [f"  - {n}" for n in names]
    if unreadable:
        out += ["", "COULD NOT BE READ (check these yourself)"] + [f"  - {n}: {note}" for n, note in unreadable]
    return "\n".join(clean(line) for line in out) + "\n", by_standard


def safe_folder_name(identifier):
    return re.sub(r"[^\w.\- ]", "_", identifier).strip(" .") or "standard"


def report(store, out, copy=False):
    out = Path(out).resolve()
    source = Path(store["folder"])
    if out == source or source in out.parents:
        raise ValueError("Choose an output folder outside the documents folder.")
    if copy and (out / "binder").exists():
        raise ValueError(f"{out / 'binder'} already exists. Choose a new output folder.")
    text, by_standard = report_text(store)
    out.mkdir(parents=True, exist_ok=True)
    (out / "gaps.txt").write_text(text, encoding="utf-8")
    rows = [[s["id"], s["text"], name] for s in store["standards"] for name in by_standard[s["id"]] or [""]]
    write_csv(out / "evidence.csv", ["standard", "text", "document"], rows)
    if copy:
        for number, standard in enumerate(store["standards"], 1):
            folder = out / "binder" / f"{number:02d} {safe_folder_name(standard['id'])}"
            folder.mkdir(parents=True)
            for name in by_standard[standard["id"]]:
                target = folder / Path(name).name
                count = 1
                while target.exists():  # two files with the same name from different folders
                    count += 1
                    target = folder / f"{Path(name).stem} ({count}){Path(name).suffix}"
                shutil.copy2(source / name, target)
    return text


def main(argv=None):
    safe_console()
    parser = argparse.ArgumentParser(description="Sort evidence documents against your standards, offline.")
    parser.add_argument("--store", default="evidence.json", help="where your decisions are kept")
    commands = parser.add_subparsers(dest="command", required=True)
    scan_command = commands.add_parser("scan", help="read the documents and suggest links")
    scan_command.add_argument("folder")
    scan_command.add_argument("standards", help="text file, one 'ID: text | keywords' per line")
    scan_command.add_argument("--model", help="local Ollama embedding model, for example embeddinggemma")
    review_command = commands.add_parser("review", help="decide what each document is evidence for")
    review_command.add_argument("--all", action="store_true", help="also show documents already sorted")
    report_command = commands.add_parser("report", help="write the gap list and the matrix")
    report_command.add_argument("out")
    report_command.add_argument("--copy", action="store_true", help="also copy documents into folders by standard")
    args = parser.parse_args(argv)
    store = load_json(args.store, {})
    save = lambda: save_json(args.store, store)

    if args.command == "scan":
        if not Path(args.folder).is_dir():
            sys.exit(f"Not a folder: {args.folder}")
        try:
            standards = binder.parse_standards(Path(args.standards).read_text(encoding="utf-8-sig"))
            model = localmodel.require(args.model) if args.model else None
            scan(args.folder, standards, store, model)
        except (OSError, ValueError, localmodel.ModelError) as error:
            sys.exit(str(error))
        save()
        documents = store["documents"].values()
        print(f"{len(documents)} file(s), {sum(1 for d in documents if d['suggestions'])} with suggestions.")
        print("Now sort them: python evidencebinder.py review")
        return
    if not store:
        sys.exit("Run 'scan' first.")
    if args.command == "review":
        try:
            review(store, save=save, again=args.all)
        except (EOFError, KeyboardInterrupt):
            print("\nStopped. Your decisions are saved.")
    else:
        try:
            print(report(store, args.out, args.copy))
        except (OSError, ValueError) as error:
            sys.exit(str(error))


if __name__ == "__main__":
    main()
