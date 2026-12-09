# Style sheet for the v2 paper

Status: the author approved all five decisions on 2026-12-09, as proposed. The form pass of the same day brought the draft to this sheet. The Markdown draft stays the source of record, and the LaTeX build prints it.

This sheet fixes the form of the paper: layout, title block, abstract, sections, citations, references, tables and quotes. It changes no claim and no number. Each rule names its source: a count of the format survey (`docs/paper_v2/FORMAT_SURVEY.md`), a rule of arXiv, the APA guide, or a choice. A choice has no count behind it, and the sheet says so. Each count that comes from the survey, and each measured value of the draft, is a marker that `scripts/multimodal_injection/paper_numbers.py` checks against `results/paper_v2/FORMAT_SURVEY.numbers.json`. A number inside a quoted rule has no marker. A value of the draft from before the form pass has none either: `results/paper_v2/FORMAT_SURVEY.numbers.json` held those values at commit `25fe66b`.

```bash
uv run python -m scripts.multimodal_injection.paper_numbers --numbers results/paper_v2/FORMAT_SURVEY.numbers.json check docs/paper_v2/STYLE_SHEET.md
```

## Five decisions of the author

| Decision | Approved on 2026-12-09 | Evidence | The draft today |
|---|---|---|---|
| Layout | One column in a plain article. This goes against the larger count | <!--n:survey.first.columns.2-->20<!--/n--> of <!--n:survey.first.rows-->31<!--/n--> first pages have two columns. The paper has no venue, and its <!--n:draft.tables-->13<!--/n--> tables need the full width | one column |
| Title | The question and the construct | Before the form pass the title had 26 words. The longest surveyed title has <!--n:survey.max.title_words-->18<!--/n--> | <!--n:draft.title_words-->13<!--/n--> words |
| Abstract | At most 250 words | Before the form pass the abstract had 323 words. The longest surveyed abstract has <!--n:survey.max.abstract_words-->282<!--/n--> | <!--n:draft.abstract_words-->250<!--/n--> words |
| Table captions | One caption above each table | Before the form pass 2 tables had a caption paragraph. The caption sits above in <!--n:survey.table.caption_position.above-->22<!--/n--> of <!--n:survey.table.rows-->30<!--/n--> coded tables | <!--n:draft.caption_paragraphs-->13<!--/n--> of <!--n:draft.tables-->13<!--/n--> tables |
| Reference entries | The authors by name, and the arXiv address | Before the form pass 18 entries held "et al." | <!--n:draft.reference_entries_et_al-->0<!--/n--> of <!--n:draft.references-->37<!--/n--> entries hold "et al." |

The rules follow with their sources. The last table gives what the form pass changed.

## Sources

- The format survey of the <!--n:survey.papers-->31<!--/n--> arXiv papers that draft 4 cites. It is not a sample of a field. Its page views are model output, and no person checked each row. Two passes coded page 1 of <!--n:survey.agreement.pairs-->10<!--/n--> papers, and the survey document shows how often they gave the same value.
- The arXiv help pages, read on 2026-12-09 through a web tool: `info.arxiv.org/help/submit/index.html`, `info.arxiv.org/help/submit_tex.html`, `info.arxiv.org/help/faq/texlive.html` and `info.arxiv.org/help/prep.html`.
- The APA guide that the author supplied. It is a handout of the Purdue Online Writing Lab that follows the 6th edition of the APA manual, and its pages were last edited in 2013 and 2016. The Purdue site said on 2026-12-09 that the 7th edition came out in October 2019 and that its 6th edition pages are out of date. The pages of the APA site did not open in the web tool, so no rule here rests on them.

The handout says that APA style is "most commonly used to cite sources within the social sciences". An APA manuscript opens with a title page, and its abstract starts on the next page. <!--n:survey.first.abstract_form.none-->0<!--/n--> of the <!--n:survey.first.rows-->31<!--/n--> first pages of the survey are such a title page: each one holds the abstract. So this sheet takes the layout from the surveyed papers. It takes two rules from the handout: a reference entry names its authors (rule 15), and the text and the reference list hold the same sources (rule 16).

## Layout

1. One column. This rule goes against the larger count: <!--n:survey.first.columns.1-->11<!--/n--> first pages have one column and <!--n:survey.first.columns.2-->20<!--/n--> have two. The reasons are these. No template family leads: the largest has <!--n:survey.first.template_family.acl-->7<!--/n--> pages, and a paper with no venue has no template of its own. <!--n:survey.first.family_columns.article.1-->4<!--/n--> of the <!--n:survey.first.template_family.article-->4<!--/n--> pages with a plain article layout have one column. The draft holds <!--n:draft.tables-->13<!--/n--> tables, the widest with <!--n:draft.widest_table_columns-->11<!--/n--> columns, and one column gives a table the full width of the page and lets it break across pages.
2. A plain LaTeX article, with no venue design and no venue line. The paper has no venue. (choice)
3. 11 point type, 1 inch margins and a Times face. The survey did not measure type size or margins. (choice)
4. Page numbers at the foot of the page. (choice)

## Title block

5. Title, author, affiliation and email address. <!--n:survey.first.emails.true-->25<!--/n--> first pages show an email address.
6. No keyword line. <!--n:survey.first.keywords.false-->22<!--/n--> first pages have none.
7. The title names the question and the construct, and it has <!--n:draft.title_words-->13<!--/n--> words. The median of the surveyed titles is <!--n:survey.median.title_words-->11<!--/n--> words and the longest has <!--n:survey.max.title_words-->18<!--/n-->. The APA handout recommends at most 12. Before the form pass the title had 26 words, because it also listed the map and the panel.

## Abstract

8. A heading "Abstract" over one paragraph on page 1. <!--n:survey.first.abstract_form.heading-->27<!--/n--> first pages use a heading, and <!--n:survey.first.abstract_form.run_in-->4<!--/n--> run the word into the text.
9. The limit for the abstract is 250 words, and the abstract has <!--n:draft.abstract_words-->250<!--/n--> today. No test holds the limit: the marker shows the count. The median of the surveyed abstracts is <!--n:survey.median.abstract_words-->208<!--/n--> words and the longest has <!--n:survey.max.abstract_words-->282<!--/n-->. The APA handout asks for 150 to 250 words. The abstract names each contribution in a clause, and Section 1 of the draft gives the detail. It holds <!--n:draft.abstract_citations-->0<!--/n--> citation marks, because an abstract is read apart from the paper: it names in words the two works it refers to. Before the form pass it had 323 words.
10. The status paragraph of the draft follows the abstract in smaller type. It is a note for a draft, and a final version can drop it. (choice)

## Sections

11. Arabic section numbers, and two levels below the title. <!--n:survey.first.section_numbering.arabic-->26<!--/n--> first pages use Arabic numbers and <!--n:survey.first.section_numbering.roman-->3<!--/n--> use Roman numbers.
12. The sections of the draft stay as they are. The table gives the count of surveyed papers with a heading of each kind, by a text pattern, and where the draft holds that kind. The draft holds the two most frequent kinds. It has no heading with the name Discussion, Threat model or Acknowledgments, and this sheet asks for none, because a section is content.

| Section kind | Surveyed papers with such a heading | In the draft |
|---|---|---|
| Related work | <!--n:survey.section.related_work-->28<!--/n--> | Section 7, Comparison with published work |
| Conclusion | <!--n:survey.section.conclusion-->27<!--/n--> | Section 10 |
| Limitations | <!--n:survey.section.limitations-->17<!--/n--> | Section 8, Limits and threats to validity |
| Discussion | <!--n:survey.section.discussion-->17<!--/n--> | none |
| Ethics | <!--n:survey.section.ethics-->14<!--/n--> | Section 9, Reproducibility, records and ethics |
| Threat model | <!--n:survey.section.threat_model-->12<!--/n--> | none |
| Acknowledgments | <!--n:survey.section.acknowledgments-->12<!--/n--> | none |
| Reproducibility | <!--n:survey.section.reproducibility-->9<!--/n--> | Section 9 |

## Citations and references

13. Numeric citation marks in brackets. A text pattern finds numeric marks in <!--n:survey.citation_style.numeric-->19<!--/n--> papers and author and year marks in <!--n:survey.citation_style.author_year-->11<!--/n-->, and it does not decide for <!--n:survey.citation_style.unclear-->1<!--/n-->. On page 1, <!--n:survey.first.citation_marks.numeric-->17<!--/n--> papers show numeric marks, <!--n:survey.first.citation_marks.author_year-->9<!--/n--> show author and year marks, and <!--n:survey.first.citation_marks.not_visible-->5<!--/n--> show no citation.
14. A numbered reference list in order of first citation, so that the numbers rise through the text. <!--n:survey.reference_list.numbered-->19<!--/n--> surveyed papers have a numbered list. The list of the draft has another order today. The build sorts it and changes no entry. (choice of order)
15. A reference entry names its authors. The APA handout asks for every name when a work has up to seven authors, and for six names, an ellipsis and the last name when it has more. `scripts/v2/paper_v2_refs.py` writes the names of each arXiv entry from the metadata of the local library, and each arXiv entry gives its address. <!--n:draft.reference_entries_et_al-->0<!--/n--> of the <!--n:draft.references-->37<!--/n--> entries of the draft hold "et al." today. Before the form pass 18 did. The survey did not measure the reference entries of the cited papers.
16. The text and the reference list hold the same sources. The handout says that each cited source must appear in the list and that each entry must be cited in the text. The build stops when one side has a source that the other side lacks.
17. arXiv compiles the source itself, so the paper carries its reference list inside the one `.tex` file. arXiv does not accept a PDF that was made from TeX without its source.

## Tables and figures

18. A caption above the table, with the label form "Table N:". The caption sits above in <!--n:survey.table.caption_position.above-->22<!--/n--> of <!--n:survey.table.rows-->30<!--/n--> coded table pages and below in <!--n:survey.table.caption_position.below-->8<!--/n-->. <!--n:survey.table.label_form.Table_N_colon-->22<!--/n--> coded tables use the label form with a colon. The source writes a caption as "Table 6.4a. Text", and the build prints it as "Table 6.4a: Text". A label holds the number of its section and a running number, such as Table 5.1. In Section 6, where each subsection is a study of its own, a label holds the number of the subsection, with a letter when the subsection has two tables. (choice of labels)
19. Horizontal rules only, and table text smaller than the body text. <!--n:survey.table.rule_style.booktabs-->25<!--/n--> coded tables use horizontal rules only, <!--n:survey.table.vertical_rules.false-->25<!--/n--> have no vertical rule, and <!--n:survey.table.table_font.smaller-->24<!--/n--> use smaller text.
20. Every table uses the full text width, may break across pages and repeats its header row. (choice, from the size of the tables of the draft)
21. Each table has a caption paragraph: a paragraph directly before the table that starts with its label, such as "Table 6.4b.". <!--n:draft.caption_paragraphs-->13<!--/n--> of the <!--n:draft.tables-->13<!--/n--> tables of the draft have one today, and the build prints it as the caption above its table. The build stops at a table with no caption paragraph, and at a label that two tables use. Before the form pass 2 tables had one.
22. The draft has <!--n:draft.figures-->0<!--/n--> figures. By a text pattern, the median of the surveyed papers is <!--n:survey.median.figures-->5<!--/n--> figures and the lowest count is <!--n:survey.min.figures-->0<!--/n-->. This sheet asks for none. A figure is content, and the author decides.

## Quotes, numbers and code

23. A direct quote stays in the line, in double quotation marks, with its citation. The draft holds <!--n:draft.quote_markers-->202<!--/n--> direct quotes, each with a marker that names its source and line. The survey did not measure quotes. The APA handout sets a quote of 40 words or more as a block. <!--n:draft.quotes_40_words-->3<!--/n--> quotes of the draft have 40 words or more, and the build leaves them in the line. (choice)
24. The PDF prints the value of each number marker. The markers stay in the Markdown source, and the checks run there.
25. File names, commands and identifiers are set in a typewriter face, and a long one may break across lines.

## Rules of arXiv that bind the build

- The submission is the TeX source, and arXiv builds the PDF itself. TeX Live 2025 is its default, and it detects pdfLaTeX from the source.
- So the build writes one plain ASCII file, `paper_v2.tex`, with no figure file and no bibliography file, and it uses only packages of TeX Live.
- File names hold only letters, digits and the characters `_ + - . , =`.
- The abstract field of the submission form takes at most 1920 characters. The abstract of the draft has <!--n:draft.abstract_characters-->1438<!--/n--> characters with its markers removed.

## The form pass of 2026-12-09

The author approved each row on 2026-12-09. A value before the pass is that of draft 4 at commit `25fe66b`, as `results/paper_v2/FORMAT_SURVEY.numbers.json` held it there. A value after the pass is a marker.

| Item | Before | After | What changed |
|---|---|---|---|
| Title length | 26 words | <!--n:draft.title_words-->13<!--/n--> words | The title keeps the question and the construct. The map and the panel stay in the abstract |
| Abstract length | 323 words | <!--n:draft.abstract_words-->250<!--/n--> words | Each contribution is named in a clause, and Section 1 gives its detail. Each limit on a claim that the abstract stated before the pass is still stated. Detail left the abstract and stays in the sections: the two conditions of the disclosure test, the flag for any mention, the crossing with the attack event and task success, the two bars of the judge gate, the five parts of the map, the examples of outside text, and the count of AgentDojo models |
| Citations in the abstract | 2 | <!--n:draft.abstract_citations-->0<!--/n--> | The two works are named in words |
| Table captions | 2 of 13 tables | <!--n:draft.caption_paragraphs-->13<!--/n--> of <!--n:draft.tables-->13<!--/n--> tables | One caption paragraph per table, in the form "Table 5.1. Text" |
| Reference entries with "et al." | 18 of 37 | <!--n:draft.reference_entries_et_al-->0<!--/n--> of <!--n:draft.references-->37<!--/n--> | A script fills the names from the library metadata, and each arXiv entry gives its address |
| Figures | 0 | <!--n:draft.figures-->0<!--/n--> | None asked. The median of the surveyed papers is <!--n:survey.median.figures-->5<!--/n-->. One figure of the cube of Section 2.3 would follow the practice |

A reader on another model compared the new title, the new abstract and the captions with the sections of the draft. Its record is the note on the form pass in `docs/paper_v2/VERIFY_V2.md`.

## What this sheet does not decide

- The venue. A venue template replaces rules 1 to 4 when the author names one.
- Two columns for a venue. The count favors them, and the author chose one column. If a venue asks for two, the tables need another build path, because the `longtable` package, which breaks a table across pages, does not work in two columns.
- The order of the sections. The survey counts which section kinds a paper has. It does not record where each section stands.
- The place of the reference list. The build keeps the order of the source, in which the list follows the appendices. The survey did not measure this order in the cited papers.
- Any claim, number or limit of the paper.
