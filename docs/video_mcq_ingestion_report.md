# SDE Video MCQ Ingestion & Cleaning Report

*Generated at 2026-12-03T12:41:02+00:00 by `scripts/scrape_sde_mcqs.py`.*

## 1. Pipeline Run Summary
- **Raw questions fetched/inspected:** 8013
- **Questions existing before run:** 0
- **Newly inserted (cleaned & deduplicated):** 405
- **Skipped duplicates (exact hash + near-dup >= 0.85 Jaccard):** 13
- **Rejected invalid/ambiguous/untagged:** 1131
- **Total active SDE MCQs stored:** 405 (`explanation_generated=true`: 2)

### Rejection Breakdown
- `invalid_or_image_dependent_stem`: 17
- `no_concept_tag`: 786
- `unsafe_or_duplicate_options`: 328

## 2. Counts by Source & Licence
| Source (Licence) | Count |
|---|---|
| CS-Bench (PRIS-NLP) (CC BY-NC 4.0) | 216 |
| coding-mcq-reasoning (HuggingFace) (MIT) | 90 |
| OpenDSA (Virginia Tech) (MIT) | 56 |
| LinkedIn Skill Assessments Quizzes (GitHub) (AGPL-3.0) | 42 |
| MMLU (college_computer_science) (MIT) | 1 |

## 3. Counts per Concept & Difficulty
| Concept ID | Concept Name | Easy | Medium | Hard | Total |
|---|---|---|---|---|---|
| `CONCEPT_SDE_PROGRAMMING_BASICS` | Programming Language Fundamentals & OOP Basics | 26 | 18 | 24 | **68** |
| `CONCEPT_SDE_GIT_GITHUB` | Git & Version Control Workflows | 13 | 1 | 2 | **16** |
| `CONCEPT_SDE_COMPLEXITY_ANALYSIS` | Asymptotic Complexity Analysis (Big-O) | 3 | 2 | 11 | **16** |
| `CONCEPT_SDE_ARRAYS_MATRICES` | Arrays, Prefix Sums & 2D Matrices | 5 | 3 | 19 | **27** |
| `CONCEPT_SDE_STRINGS` | Strings & Pattern Matching | 5 | 3 | 8 | **16** |
| `CONCEPT_SDE_HASHING` | Hashing, Hash Maps & Hash Sets | 11 | 3 | 2 | **16** |
| `CONCEPT_SDE_SORTING` | Sorting Algorithms & Stability | 11 | 6 | 4 | **21** |
| `CONCEPT_SDE_BINARY_SEARCH` | Binary Search & Monotonic Search | 7 | 8 | 2 | **17** |
| `CONCEPT_SDE_TWO_POINTERS` | Two Pointers Technique | 4 | 1 | 0 | **5** |
| `CONCEPT_SDE_SLIDING_WINDOW` | Sliding Window & Monotonic Deque | 3 | 9 | 3 | **15** |
| `CONCEPT_SDE_LINKED_LISTS` | Linked Lists & Pointer Manipulation | 8 | 3 | 4 | **15** |
| `CONCEPT_SDE_STACKS` | Stacks & Monotonic Stack Applications | 6 | 9 | 0 | **15** |
| `CONCEPT_SDE_QUEUES_DEQUES` | Queues, Circular Buffers & Deques | 8 | 5 | 2 | **15** |
| `CONCEPT_SDE_RECURSION` | Recursion & Divide and Conquer | 11 | 3 | 2 | **16** |
| `CONCEPT_SDE_BACKTRACKING` | Backtracking & Combinatorial Search | 6 | 5 | 4 | **15** |
| `CONCEPT_SDE_BIT_MANIPULATION` | Bit Manipulation & Binary Representation | 6 | 6 | 3 | **15** |
| `CONCEPT_SDE_GREEDY` | Greedy Algorithms & Interval Scheduling | 3 | 2 | 1 | **6** |
| `CONCEPT_SDE_BINARY_TREES` | Binary Trees & Tree Traversals | 9 | 6 | 1 | **16** |
| `CONCEPT_SDE_BST` | Binary Search Trees & Balanced Trees | 11 | 2 | 2 | **15** |
| `CONCEPT_SDE_HEAPS` | Heaps & Priority Queues | 10 | 4 | 1 | **15** |
| `CONCEPT_SDE_TRIES` | Tries (Prefix Trees) | 3 | 6 | 3 | **12** |
| `CONCEPT_SDE_GRAPHS_TRAVERSAL` | Graphs: Representations, BFS, DFS & Topological Sort | 19 | 7 | 7 | **33** |
| `CONCEPT_SDE_GRAPHS_SHORTEST_MST` | Graphs: Shortest Paths & Minimum Spanning Trees | 10 | 2 | 3 | **15** |
| `CONCEPT_SDE_UNION_FIND` | Disjoint Set Union (Union-Find) | 3 | 4 | 4 | **11** |
| `CONCEPT_SDE_DP_FUNDAMENTALS` | Dynamic Programming Fundamentals (1D & Knapsack) | 2 | 0 | 13 | **15** |
| `CONCEPT_SDE_DP_2D_STRINGS` | 2D Dynamic Programming (LCS, Edit Distance & Grids) | 0 | 2 | 13 | **15** |
| `CONCEPT_SDE_INTERVIEW_PATTERNS` | Mixed Algorithmic Patterns & Complexity Trade-offs | 45 | 39 | 17 | **101** |
| `CONCEPT_SDE_OOP_LLD` | Object-Oriented Programming & Low-Level Design | 5 | 4 | 6 | **15** |
| `CONCEPT_SDE_DBMS` | DBMS: ER Model, Normalisation, ACID & Indexing | 12 | 7 | 2 | **21** |
| `CONCEPT_SDE_SQL` | SQL Queries, Joins, Aggregations & Window Functions | 9 | 6 | 0 | **15** |
| `CONCEPT_SDE_OS` | Operating Systems: Processes, Scheduling, Deadlocks & Memory | 21 | 7 | 16 | **44** |
| `CONCEPT_SDE_NETWORKS` | Computer Networks: OSI/TCP-IP, TCP/UDP, HTTP & DNS | 30 | 21 | 5 | **56** |
| `CONCEPT_SDE_SYSTEM_DESIGN_HLD` | High-Level System Design & Distributed Systems | 4 | 3 | 8 | **15** |
| `CONCEPT_SDE_BACKEND_DOCKER` | Backend APIs, Auth & Containers (Docker) | 6 | 7 | 3 | **16** |
| `CONCEPT_SDE_INTERVIEW_READINESS` | Engineering Best Practices & Technical Interview Readiness | 10 | 4 | 1 | **15** |
