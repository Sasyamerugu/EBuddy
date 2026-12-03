# SDE Video MCQ Ingestion & Verification Report

*Generated at 2026-12-03T14:02:38+00:00 by `scripts/scrape_sde_mcqs.py`.*

## 1. Pipeline Run Summary
- **Raw questions fetched/inspected (cached permissive sources):** 5532
- **Questions existing before run:** 0
- **Newly inserted (cleaned, verified & deduplicated):** 419
- **Skipped duplicates (exact hash + near-dup):** 13
- **Rejected invalid/untagged/relevance-failed:** 2505
- **Total active SDE MCQs stored:** 419 (sourced: 327, verified generated: 92, `explanation_generated=true`: 4)

### Rejection Breakdown
- `invalid_or_image_dependent_stem`: 33
- `llm_relevance_rejected`: 78
- `no_concept_tag`: 2126
- `unsafe_or_duplicate_options`: 268

## 2. Counts by Source & Licence
| Source (Licence) | Count |
|---|---|
| coding-mcq-reasoning (HuggingFace) (MIT) | 220 |
| OpenDSA (Virginia Tech) (MIT) | 100 |
| EBuddy Concept Assessment Bank (CC BY 4.0 (Generated)) | 92 |
| CS-Bench (PRIS-NLP) (CC BY-NC 4.0) | 4 |
| Open Trivia Database (Category 18: Computers) (CC BY-SA 4.0) | 3 |

## 3. Counts per Concept, Difficulty & Provenance
| Concept ID | Concept Name | Easy | Medium | Hard | Sourced | Generated | Total |
|---|---|---|---|---|---|---|---|
| `CONCEPT_SDE_PROGRAMMING_BASICS` | Programming Language Fundamentals & OOP Basics | 6 | 5 | 10 | 21 | 0 | **21** |
| `CONCEPT_SDE_GIT_GITHUB` | Git & Version Control Workflows | 12 | 0 | 1 | 13 | 0 | **13** |
| `CONCEPT_SDE_COMPLEXITY_ANALYSIS` | Asymptotic Complexity Analysis (Big-O) | 5 | 2 | 10 | 17 | 0 | **17** |
| `CONCEPT_SDE_ARRAYS_MATRICES` | Arrays, Prefix Sums & 2D Matrices | 4 | 0 | 10 | 14 | 0 | **14** |
| `CONCEPT_SDE_STRINGS` | Strings & Pattern Matching | 1 | 0 | 11 | 12 | 0 | **12** |
| `CONCEPT_SDE_HASHING` | Hashing, Hash Maps & Hash Sets | 12 | 2 | 1 | 15 | 0 | **15** |
| `CONCEPT_SDE_SORTING` | Sorting Algorithms & Stability | 10 | 3 | 2 | 15 | 0 | **15** |
| `CONCEPT_SDE_BINARY_SEARCH` | Binary Search & Monotonic Search | 2 | 2 | 11 | 10 | 5 | **15** |
| `CONCEPT_SDE_TWO_POINTERS` | Two Pointers Technique | 5 | 5 | 0 | 0 | 10 | **10** |
| `CONCEPT_SDE_SLIDING_WINDOW` | Sliding Window & Monotonic Deque | 5 | 4 | 2 | 2 | 9 | **11** |
| `CONCEPT_SDE_LINKED_LISTS` | Linked Lists & Pointer Manipulation | 9 | 1 | 5 | 15 | 0 | **15** |
| `CONCEPT_SDE_STACKS` | Stacks & Monotonic Stack Applications | 8 | 2 | 5 | 15 | 0 | **15** |
| `CONCEPT_SDE_QUEUES_DEQUES` | Queues, Circular Buffers & Deques | 8 | 4 | 1 | 9 | 4 | **13** |
| `CONCEPT_SDE_RECURSION` | Recursion & Divide and Conquer | 10 | 1 | 1 | 12 | 0 | **12** |
| `CONCEPT_SDE_BACKTRACKING` | Backtracking & Combinatorial Search | 5 | 7 | 3 | 4 | 11 | **15** |
| `CONCEPT_SDE_BIT_MANIPULATION` | Bit Manipulation & Binary Representation | 1 | 3 | 11 | 15 | 0 | **15** |
| `CONCEPT_SDE_GREEDY` | Greedy Algorithms & Interval Scheduling | 5 | 4 | 2 | 1 | 10 | **11** |
| `CONCEPT_SDE_BINARY_TREES` | Binary Trees & Tree Traversals | 3 | 6 | 6 | 15 | 0 | **15** |
| `CONCEPT_SDE_BST` | Binary Search Trees & Balanced Trees | 3 | 2 | 7 | 12 | 0 | **12** |
| `CONCEPT_SDE_HEAPS` | Heaps & Priority Queues | 3 | 4 | 6 | 13 | 0 | **13** |
| `CONCEPT_SDE_TRIES` | Tries (Prefix Trees) | 1 | 0 | 1 | 2 | 0 | **2** |
| `CONCEPT_SDE_GRAPHS_TRAVERSAL` | Graphs: Representations, BFS, DFS & Topological Sort | 10 | 0 | 5 | 15 | 0 | **15** |
| `CONCEPT_SDE_GRAPHS_SHORTEST_MST` | Graphs: Shortest Paths & Minimum Spanning Trees | 3 | 6 | 6 | 11 | 4 | **15** |
| `CONCEPT_SDE_UNION_FIND` | Disjoint Set Union (Union-Find) | 5 | 5 | 5 | 6 | 9 | **15** |
| `CONCEPT_SDE_DP_FUNDAMENTALS` | Dynamic Programming Fundamentals (1D & Knapsack) | 4 | 2 | 4 | 10 | 0 | **10** |
| `CONCEPT_SDE_DP_2D_STRINGS` | 2D Dynamic Programming (LCS, Edit Distance & Grids) | 5 | 4 | 3 | 3 | 9 | **12** |
| `CONCEPT_SDE_INTERVIEW_PATTERNS` | Mixed Algorithmic Patterns & Complexity Trade-offs | 0 | 0 | 0 | 0 | 0 | **0** |
| `CONCEPT_SDE_OOP_LLD` | Object-Oriented Programming & Low-Level Design | 12 | 2 | 1 | 15 | 0 | **15** |
| `CONCEPT_SDE_DBMS` | DBMS: ER Model, Normalisation, ACID & Indexing | 6 | 2 | 7 | 15 | 0 | **15** |
| `CONCEPT_SDE_SQL` | SQL Queries, Joins, Aggregations & Window Functions | 11 | 1 | 3 | 15 | 0 | **15** |
| `CONCEPT_SDE_OS` | Operating Systems: Processes, Scheduling, Deadlocks & Memory | 4 | 4 | 6 | 14 | 0 | **14** |
| `CONCEPT_SDE_NETWORKS` | Computer Networks: OSI/TCP-IP, TCP/UDP, HTTP & DNS | 5 | 2 | 8 | 15 | 0 | **15** |
| `CONCEPT_SDE_SYSTEM_DESIGN_HLD` | High-Level System Design & Distributed Systems | 6 | 6 | 1 | 3 | 10 | **13** |
| `CONCEPT_SDE_BACKEND_DOCKER` | Backend APIs, Auth & Containers (Docker) | 5 | 6 | 3 | 3 | 11 | **14** |
| `CONCEPT_SDE_INTERVIEW_READINESS` | Engineering Best Practices & Technical Interview Readiness | 2 | 0 | 1 | 3 | 0 | **3** |

## 4. LLM Generation Verification Summary
| Concept ID | Raw Generated | Rejected Shape | Rejected Exec | Rejected Blind Consensus | Accepted |
|---|---|---|---|---|---|
| `CONCEPT_SDE_BACKEND_DOCKER` | 11 | 0 | 0 | 0 | **11** |
| `CONCEPT_SDE_BACKTRACKING` | 11 | 0 | 0 | 0 | **11** |
| `CONCEPT_SDE_BINARY_SEARCH` | 5 | 0 | 0 | 0 | **5** |
| `CONCEPT_SDE_DP_2D_STRINGS` | 11 | 0 | 1 | 1 | **9** |
| `CONCEPT_SDE_DP_FUNDAMENTALS` | 0 | 0 | 0 | 0 | **0** |
| `CONCEPT_SDE_GRAPHS_SHORTEST_MST` | 5 | 0 | 0 | 1 | **4** |
| `CONCEPT_SDE_GREEDY` | 11 | 0 | 1 | 0 | **10** |
| `CONCEPT_SDE_QUEUES_DEQUES` | 6 | 0 | 2 | 0 | **4** |
| `CONCEPT_SDE_SLIDING_WINDOW` | 11 | 0 | 2 | 0 | **9** |
| `CONCEPT_SDE_SYSTEM_DESIGN_HLD` | 11 | 0 | 1 | 0 | **10** |
| `CONCEPT_SDE_TRIES` | 0 | 0 | 0 | 0 | **0** |
| `CONCEPT_SDE_TWO_POINTERS` | 11 | 0 | 1 | 0 | **10** |
| `CONCEPT_SDE_UNION_FIND` | 9 | 0 | 0 | 0 | **9** |
