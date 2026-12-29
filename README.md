# EvidenceBinder

**Know which standards still have no evidence, before the reviewers arrive.**

EvidenceBinder reads a folder of accreditation or quality assurance documents, suggests which of your standards each one might support, and lists the gaps after you have decided. It never claims that a standard is met.

## Features

- You supply the standards, so it works with any framework
- Suggestions show the shared words and the passage they came from
- Only links confirmed by a person count
- Gap list, a standard-by-document CSV, and optional copies sorted into one folder per standard
- A changed file must be decided again
- Lists files it could not read
- Works offline; original files are never moved or changed

## Setup

Needs [Python](https://www.python.org) 3.12 or newer. These optional steps need internet once:

```
python -m pip install pypdf          # to read PDF files
ollama pull embeddinggemma           # extra suggestions by meaning, after installing https://ollama.com
```

If you use Ollama, set `OLLAMA_NO_CLOUD=1` and restart it. Cloud models are refused.

## Try the example

The standards and documents in `example` are invented.

```
python evidencebinder.py scan example/documents example/standards.txt
python evidencebinder.py review
python evidencebinder.py report binder-out --copy
```

## Your standards

One per line. Keywords after `|` improve the suggestions a lot.

```
1.2: Student feedback on courses is collected and acted upon | survey, feedback
```

## Review

For each document, type the IDs it is evidence for (`1.2, 3.1`), `a` to accept the suggestions, `none`, `s` to skip, `l` to list the standards, `o` to open the file, or `q` to stop. Use `review --all` to change earlier decisions. Add `--model embeddinggemma` to `scan` for suggestions by meaning.

## How it works

Documents are cut into passages. Each passage is compared with each standard by the words they share, weighted so that rare words count more. With a model, the two closest standards by meaning are also shown. No cut-off for these has been tested, so they can be irrelevant.

## Limits

- Suggestions are often incomplete or wrong. Their accuracy has not been measured.
- A linked document may still be weak, out of date or incomplete. That judgement is yours.
- Scanned pages and photos are not read (no OCR). Sort them by hand during review.
- Word, text and PDF files only; no spreadsheets or presentations.
- English is assumed for word matching.
- `evidence.json` and the reports contain names and passages from your documents and are not encrypted.

## Licences

EvidenceBinder is MIT. [pypdf](https://pypi.org/project/pypdf/) is BSD-3-Clause. EmbeddingGemma is covered by Google's [Gemma Terms of Use](https://ai.google.dev/gemma/terms). Ollama is MIT.

## Run the tests

```
python -m unittest
```

The tests use a fake model and need nothing installed.

## Ideas for contributions

- OCR for scanned documents
- Evidence dates and expiry reminders
- A local web page for reviewing

## License

[MIT](LICENSE)
