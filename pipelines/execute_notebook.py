"""Execute the presentation notebook and retain compact outputs, never fetch data."""

import argparse
from pathlib import Path

import nbformat
from nbclient import NotebookClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cwd", choices=["root", "notebooks"], default="root")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    path = root / "notebooks/01_ingestion_results.ipynb"
    notebook = nbformat.read(path, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    nbformat.validate(notebook)
    cwd = root if args.cwd == "root" else root / "notebooks"
    client = NotebookClient(
        notebook,
        timeout=600,
        kernel_name="python3",
        resources={"metadata": {"path": str(cwd)}},
    )
    # On failure, retain the error output and propagate a nonzero exit.
    try:
        client.execute()
    finally:
        nbformat.write(notebook, path)
    print(
        f"Executed {path.name} from {args.cwd}; outputs saved ({path.stat().st_size:,} bytes)"
    )


if __name__ == "__main__":
    main()
