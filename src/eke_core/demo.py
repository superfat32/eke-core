"""Run the full local evidence handoff on invented source material."""
import json
from contextlib import closing
from .retrieval import PageIndex
from .handoff import prepare


def main():
    with closing(PageIndex()) as index:
        source = index.put_document("Example recorder, edition 1", [
            "The base recorder accepts a nominal input of 12 V DC.",
            "The optional sensor module accepts 5 V DC."])
        result = prepare(index, "What is the recorder's nominal input?",
                         {"Q1": "base recorder nominal input"}, sources=[source])
        print(json.dumps(result["messages"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
