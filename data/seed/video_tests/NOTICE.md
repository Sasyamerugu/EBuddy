# Third-Party Open-Source Notices & Attributions (SDE Video MCQ Bank)

Every external MCQ in `data/seed/video_tests/questions.json` is permissively licensed (`MIT`). Zero `CC BY-NC` (`CS-Bench`), `CC BY-SA` (`Open Trivia Database`), `AGPL`, or restricted third-party items are retained.

## 1. OpenDSA (Virginia Tech) — MIT License
- **Items in bank:** 99 MCQs
- **Repository:** https://github.com/OpenDSA/OpenDSA
- **License file:** https://github.com/OpenDSA/OpenDSA/blob/master/MIT-license.txt
- **Copyright:** `Copyright (c) 2011-2025 - Ville Karavirta and Cliff Shaffer`

## 2. coding-mcq-reasoning (Hugging Face) — MIT Metadata / Upstream CodeMMLU Provenance
- **Items in bank:** 218 MCQs
- **Dataset:** https://huggingface.co/datasets/tuandunghcmut/coding-mcq-reasoning
- **Metadata license:** `mit` (note: dataset card body text lists `Apache 2.0`)
- **Copyright / Maintainer:** `tuandunghcmut` (Hugging Face dataset maintainers)

These 218 MCQs come from `tuandunghcmut/coding-mcq-reasoning`, which derives its base questions from the [CodeMMLU benchmark](https://arxiv.org/abs/2410.01999) (`Fsoft-AIC/CodeMMLU`) enriched with GPT-4o step-by-step reasoning. According to the CodeMMLU paper (Section 3.1, Table 2, and Appendix A.3), CodeMMLU's knowledge-based MCQs were collected from publicly visible third-party websites and crawls—specifically **GeeksforGeeks**, **W3Schools**, **LeetCode**, and **Common Crawl (~61%)**—under research fair-use / Copyright Act 1957 claims, while the downstream dataset card itself exhibits a licence conflict between `mit` in its Hugging Face YAML frontmatter and `Apache 2.0` in its markdown `## License` section.

## 3. anu1436/Python_MCQ_Quiz (GitHub) — MIT License
- **Items in bank:** 5 MCQs
- **Repository:** https://github.com/anu1436/Python_MCQ_Quiz
- **License file:** https://github.com/anu1436/Python_MCQ_Quiz/blob/main/LICENSE
- **Copyright:** `Copyright (c) 2023 anu1436`

---

### Standard MIT Permission Notice

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

---

## 4. Original Concept & Sub-Topic Gap Items
- **Items in bank:** 195 MCQs (`EBuddy Concept Assessment Bank`, `CC BY 4.0 (Generated)`)
- **Verification:** Code/trace items executed in isolated Python; conceptual items independently cross-checked via blind-solver consensus; generation model, timestamp, and verification method recorded per question.
