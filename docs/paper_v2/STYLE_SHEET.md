# Style sheet for the v2 paper

Status: proposal of 2026-12-09. The author has not approved it. Until he does, the text of the draft does not change, and the LaTeX build is a preview.

This sheet fixes the form of the paper: layout, title block, abstract, sections, citations, references, tables and quotes. It changes no claim and no number. Each rule names its source: a count of the format survey (`docs/paper_v2/FORMAT_SURVEY.md`), a rule of arXiv, the APA guide, or a choice. A choice has no count behind it, and the sheet says so. Each count that comes from the survey, and each measured value of the draft, is a marker that `scripts/multimodal_injection/paper_numbers.py` checks against `results/paper_v2/FORMAT_SURVEY.numbers.json`. A number inside a quoted rule or inside a proposal has no marker.

```bash
uv run python -m scripts.multimodal_injection.paper_numbers --numbers results/paper_v2/FORMAT_SURVEY.numbers.json check docs/paper_v2/STYLE_SHEET.md
```

## Five decisions for the author

| Decision | Proposal | Evidence |
|---|---|---|
| Layout | One column in a plain article. This goes against the larger count | <!--n:survey.first.columns.2-->20<!--/n--> of <!--n:survey.first.rows-->31<!--/n--> first pages have two columns. The paper has no venue, and its <!--n:draft.tables-->13<!--/n--> tables need the full width |
| Title | The question and the construct, 13 words | The title has <!--n:draft.title_words-->26<!--/n--> words. The longest surveyed title has <!--n:survey.max.title_words-->18<!--/n--> |
| Abstract | At most 250 words | The abstract has <!--n:draft.abstract_words-->323<!--/n--> words. The longest surveyed abstract has <!--n:survey.max.abstract_words-->282<!--/n--> |
| Table captions | One caption above each table | <!--n:draft.caption_paragraphs-->2<!--/n--> of <!--n:draft.tables-->13<!--/n--> tables have a caption paragraph. The caption sits above in <!--n:survey.table.caption_position.above-->22<!--/n--> of <!--n:survey.table.rows-->30<!--/n--> coded tables |
| Reference entries | The authors by name, and the arXiv address | <!--n:draft.reference_entries_et_al-->18<!--/n--> of <!--n:draft.references-->37<!--/n--> entries hold "et al." |

The rules follow with their sources. The gap list at the end gives each proposal in full.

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
7. The title of the draft has <!--n:draft.title_words-->26<!--/n--> words. That is more than every surveyed title: the median is <!--n:survey.median.title_words-->11<!--/n--> words and the longest has <!--n:survey.max.title_words-->18<!--/n-->. The APA handout recommends at most 12. Proposal in the gap list.

## Abstract

8. A heading "Abstract" over one paragraph on page 1. <!--n:survey.first.abstract_form.heading-->27<!--/n--> first pages use a heading, and <!--n:survey.first.abstract_form.run_in-->4<!--/n--> run the word into the text.
9. The abstract of the draft has <!--n:draft.abstract_words-->323<!--/n--> words. That is more than every surveyed abstract: the median is <!--n:survey.median.abstract_words-->208<!--/n--> words and the longest has <!--n:survey.max.abstract_words-->282<!--/n-->. The APA handout asks for 150 to 250 words. Proposal in the gap list.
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
15. A reference entry names its authors. The APA handout asks for every name when a work has up to seven authors, and for six names, an ellipsis and the last name when it has more. <!--n:draft.reference_entries_et_al-->18<!--/n--> of the <!--n:draft.references-->37<!--/n--> entries of the draft name one author and "et al." today. The survey did not measure the reference entries of the cited papers. Proposal in the gap list.
16. The text and the reference list hold the same sources. The handout says that each cited source must appear in the list and that each entry must be cited in the text. The build stops when one side has a source that the other side lacks.
17. arXiv compiles the source itself, so the paper carries its reference list inside the one `.tex` file. arXiv does not accept a PDF that was made from TeX without its source.

## Tables and figures

18. A caption above the table, with the label form "Table N:". The caption sits above in <!--n:survey.table.caption_position.above-->22<!--/n--> of <!--n:survey.table.rows-->30<!--/n--> coded table pages and below in <!--n:survey.table.caption_position.below-->8<!--/n-->. <!--n:survey.table.label_form.Table_N_colon-->22<!--/n--> coded tables use the label form with a colon. The source writes a caption as "Table 6.4a. Text", and the build prints it as "Table 6.4a: Text".
19. Horizontal rules only, and table text smaller than the body text. <!--n:survey.table.rule_style.booktabs-->25<!--/n--> coded tables use horizontal rules only, <!--n:survey.table.vertical_rules.false-->25<!--/n--> have no vertical rule, and <!--n:survey.table.table_font.smaller-->24<!--/n--> use smaller text.
20. Every table uses the full text width, may break across pages and repeats its header row. (choice, from the size of the tables of the draft)
21. <!--n:draft.caption_paragraphs-->2<!--/n--> of the <!--n:draft.tables-->13<!--/n--> tables of the draft have a caption paragraph today, a paragraph directly before the table that starts with its label, such as "Table 6.4b.". The build prints such a paragraph as the caption above its table. A table with no caption paragraph gets none. Proposal in the gap list.
22. The draft has <!--n:draft.figures-->0<!--/n--> figures. By a text pattern, the median of the surveyed papers is <!--n:survey.median.figures-->5<!--/n--> figures and the lowest count is <!--n:survey.min.figures-->0<!--/n-->. This sheet asks for none. A figure is content, and the author decides.

## Quotes, numbers and code

23. A direct quote stays in the line, in double quotation marks, with its citation. The draft holds <!--n:draft.quote_markers-->202<!--/n--> direct quotes, each with a marker that names its source and line. The survey did not measure quotes. The APA handout sets a quote of 40 words or more as a block. <!--n:draft.quotes_40_words-->3<!--/n--> quotes of the draft have 40 words or more, and the build leaves them in the line. (choice)
24. The PDF prints the value of each number marker. The markers stay in the Markdown source, and the checks run there.
25. File names, commands and identifiers are set in a typewriter face, and a long one may break across lines.

## Rules of arXiv that bind the build

- The submission is the TeX source, and arXiv builds the PDF itself. TeX Live 2025 is its default, and it detects pdfLaTeX from the source.
- So the build writes one plain ASCII file, `paper_v2.tex`, with no figure file and no bibliography file, and it uses only packages of TeX Live.
- File names hold only letters, digits and the characters `_ + - . , =`.
- The abstract field of the submission form takes at most 1920 characters. The abstract of the draft has <!--n:draft.abstract_characters-->1855<!--/n--> characters with its markers removed.

## Gap list for draft 4

Each row needs the author's word before the draft text changes. A change of text also needs a claim check.

| Item | Today | Common practice or rule | Proposal |
|---|---|---|---|
| Title length | <!--n:draft.title_words-->26<!--/n--> words | median <!--n:survey.median.title_words-->11<!--/n--> words, longest <!--n:survey.max.title_words-->18<!--/n--> | Keep the question and the construct, and cut the list: "Did the agent tell the user? A disclosure construct for indirect prompt injection" (13 words). The map and the panel stay in the abstract |
| Abstract length | <!--n:draft.abstract_words-->323<!--/n--> words | median <!--n:survey.median.abstract_words-->208<!--/n--> words, longest <!--n:survey.max.abstract_words-->282<!--/n--> | Cut to at most 250 words. The contribution list of Section 1 gives the detail of each contribution, so the abstract can name each one in a clause. The cut keeps each bound that the abstract states today |
| Citations in the abstract | <!--n:draft.abstract_citations-->2<!--/n--> | not measured | Name the works in words. A citation mark means nothing in an abstract that is read apart from the paper |
| Table captions | <!--n:draft.caption_paragraphs-->2<!--/n--> of <!--n:draft.tables-->13<!--/n--> tables | caption above, <!--n:survey.table.caption_position.above-->22<!--/n--> of <!--n:survey.table.rows-->30<!--/n--> | One caption paragraph per table, in the form "Table 5.1. Text", from the sentence that introduces the table today |
| Reference entries | <!--n:draft.reference_entries_et_al-->18<!--/n--> of <!--n:draft.references-->37<!--/n--> with "et al." | the authors by name (APA handout) | Fill the names from the library metadata by script, and add the arXiv address |
| Figures | <!--n:draft.figures-->0<!--/n--> | median <!--n:survey.median.figures-->5<!--/n--> | None asked. One figure of the cube of Section 2.3 would follow the practice |

## What this sheet does not decide

- The venue. A venue template replaces rules 1 to 4 when the author names one.
- Two columns. The count favors them, and the author may choose them. The tables then need another build path, because the `longtable` package, which breaks a table across pages, does not work in two columns.
- The order of the sections. The survey counts which section kinds a paper has. It does not record where each section stands.
- The place of the reference list. The build keeps the order of the source, in which the list follows the appendices. The survey did not measure this order in the cited papers.
- Any claim, number or limit of the paper.
