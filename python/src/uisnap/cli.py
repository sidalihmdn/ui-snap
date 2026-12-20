"""Command line: accept some of the differences found by the last failed run."""

import argparse
import sys
from pathlib import Path

from .capture import Capture
from .compare import compare
from .store import Store


def accept(pending: Store, text: str) -> tuple[int, int]:
    """Accept the issues whose message or test id contains `text`. Returns (accepted, remaining)."""
    reference = Store(Path(pending.env["reference"]), pending.path.stem)
    updates, accepted, remaining = [], 0, 0
    for key, current in pending.captures.items():
        ref = reference.captures.get(key)
        if ref is None:
            raise SystemExit(f"{key} n'a pas de référence propre : utiliser --ui-update à cette taille.")
        current.images = {d: pending.load_image(d) for d in {i["image"] for i in current.items if "image" in i}}
        issues = compare(ref, current, reference.load_image)
        chosen = [i for i in issues if _matches(i, text)]
        others = [i for i in issues if not _matches(i, text)]
        remaining += len(others)
        if not chosen:
            continue
        accepted += len(chosen)
        # Start from the new screen, then put back the old look of every element that was not accepted.
        items, images = list(current.items), dict(current.images)
        for issue in others:
            if issue.ref is None or issue.cur is None:
                continue
            place = next(k for k, item in enumerate(current.items) if item is issue.cur)
            keep = {k: issue.cur[k] for k in ("rect", "visible", "parent", "path", "pin", "wraps", "children", "partial") if k in issue.cur}
            items[place] = {**issue.ref, **keep}
            if digest := issue.ref.get("image"):
                images[digest] = reference.load_image(digest)
        merged = Capture(current.width, items, images, current.height)
        # Proof: the new reference must still report exactly what was not accepted.
        still = compare(merged, current, images.__getitem__)
        lost = {_key(i) for i in others} - {_key(i) for i in still}
        if lost:
            raise SystemExit("Rien n'a été accepté : ces anomalies seraient masquées. Les corriger d'abord, ou les accepter aussi.\n"
                             + "\n".join(f"  - {message}" for _, message in sorted(lost)))
        updates.append(merged)
    env = {k: v for k, v in pending.env.items() if k != "reference"}
    for merged in updates:
        reference.save(merged, env)
    return accepted, remaining


def _key(issue):
    return issue.code, issue.message


def _matches(issue, text):
    ids = {e.get("testid") for e in (issue.ref, issue.cur) if e}
    return text in ids or text.lower() in issue.message.lower()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="uisnap")
    commands = parser.add_subparsers(dest="command", required=True)
    cmd = commands.add_parser("accept", help="accepter une partie des différences du dernier échec")
    cmd.add_argument("screen", help="nom de l'écran")
    cmd.add_argument("text", help="texte présent dans l'anomalie (nom d'élément, couleur...) ou data-testid")
    cmd.add_argument("--report", default="ui-report", type=Path, help="dossier du rapport")
    args = parser.parse_args(argv)
    if not args.text.strip():
        parser.error("text ne peut pas être vide")
    found = [f for f in args.report.glob("**/pending/*.json") if f.stem == args.screen]
    if len(found) != 1:
        sys.exit(f"{len(found)} échec(s) enregistré(s) pour « {args.screen} » dans {args.report}, il en faut un seul."
                 + "".join(f"\n  {f}" for f in found))
    accepted, remaining = accept(Store(found[0].parent, args.screen), args.text)
    print(f"{accepted} anomalie(s) acceptée(s), {remaining} restante(s).")
    if not accepted:
        sys.exit(1)
