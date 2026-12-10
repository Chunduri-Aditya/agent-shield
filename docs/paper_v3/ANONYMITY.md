# Anonymity of the v3 build

Status: a note for the author. It says what the anonymous build of the v3 draft hides and what it leaves for a reviewer to find.

```bash
make paper-v3-anon-tex   # build/paper_v3/paper_v3_anon.tex
make paper-v3-anon-pdf   # build/paper_v3/paper_v3_anon.pdf
```

## What the build does

The flag `--anonymous` of `scripts/v2/paper_v2_tex.py` writes its own file, `build/paper_v3/paper_v3_anon.tex`, and never writes over `build/paper_v3/paper_v3.tex`. The draft file stays as it is.

Before the build, the rows of `ANONYMOUS` change the Markdown that the build reads:

- The author line becomes "Anonymous authors, Affiliation withheld for review", with no email address.
- A DOI or a URL of the preprint or of the repository of the authors becomes "withheld for review".
- The given name of the author inside a quote becomes "the author". The quote is then no longer verbatim, so the build sets the changed words in square brackets.

After the build, the rows of `BANNED` are searched in the tex, case blind: the given name and the family name of the author, the user name of the email address, the affiliation and its short name, the Zenodo record number of the preprint with or without its DOI prefix, the owner and name of the repository, and a URL that holds the owner name. The search also reads each line with the break points of the build removed. If one row is found, the command writes no file and exits 1 with the tex line of each hit. So a name that no row of `ANONYMOUS` replaces stops the build.

On the committed draft only the author line changes. No quote of the draft holds the name of the author, and the draft holds no DOI or URL of the preprint or of the repository.

## What stays

The flag hides names in the built file only. A reviewer who searches can identify the authors:

- The paper cites the earlier preprint of its authors and the erratum of that preprint as their own work ("our earlier preprint", "our erratum"). A reader learns that the authors of the paper wrote both, and the preprint names them.
- The history of the repository is public, and its commits name the author.
- Appendix A names files of the repository, and the records carry file paths, hashes and commit ids. A search for one of them leads to the public repository and its owner.

## What strict double blind review needs

- The self citations rewritten in the third person, so that the paper cites the preprint and the erratum as the work of other authors.
- An anonymized copy of the artifact: the code and the records with no history and no owner name, at an address that does not name the authors.
- A venue template. No venue template is applied yet, and a venue may set its own rules for an anonymous submission.
