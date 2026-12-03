# SDE Video MCQ Ingestion & Cleaning Report

*Generated at 2026-12-03T12:15:59+00:00 by `scripts/scrape_sde_mcqs.py`.*

## 1. Pipeline Run Summary
- **Raw questions fetched/inspected:** 8013
- **Questions existing before run:** 412
- **Newly inserted (cleaned & deduplicated):** 0
- **Skipped duplicates (exact hash + near-dup >= 0.85 Jaccard):** 412
- **Rejected invalid/ambiguous/untagged:** 838
- **Total active SDE MCQs stored:** 412 (`explanation_generated=true`: 2)

### Rejection Breakdown
- `invalid_or_image_dependent_stem`: 17
- `no_concept_tag`: 468
- `unsafe_or_duplicate_options`: 353

## 2. Counts by Source & Licence
| Source (Licence) | Count |
|---|---|
| CS-Bench (PRIS-NLP) (CC BY-NC 4.0) | 219 |
| coding-mcq-reasoning (HuggingFace) (MIT) | 88 |
| OpenDSA (Virginia Tech) (MIT) | 59 |
| LinkedIn Skill Assessments Quizzes (GitHub) (AGPL-3.0) | 45 |
| MMLU (college_computer_science) (MIT) | 1 |

## 3. Counts per Concept & Difficulty
| Concept ID | Concept Name | Easy | Medium | Hard | Total |
|---|---|---|---|---|---|
| `CONCEPT_SDE_PROGRAMMING_BASICS` | Programming Language Fundamentals & OOP Basics | 50 | 32 | 47 | **129** |
| `CONCEPT_SDE_GIT_GITHUB` | Git & Version Control Workflows | 13 | 0 | 2 | **15** |
| `CONCEPT_SDE_COMPLEXITY_ANALYSIS` | Asymptotic Complexity Analysis (Big-O) | 3 | 2 | 12 | **17** |
| `CONCEPT_SDE_ARRAYS_MATRICES` | Arrays, Prefix Sums & 2D Matrices | 3 | 2 | 10 | **15** |
| `CONCEPT_SDE_STRINGS` | Strings & Pattern Matching | 6 | 3 | 6 | **15** |
| `CONCEPT_SDE_HASHING` | Hashing, Hash Maps & Hash Sets | 10 | 3 | 2 | **15** |
| `CONCEPT_SDE_SORTING` | Sorting Algorithms & Stability | 12 | 6 | 3 | **21** |
| `CONCEPT_SDE_BINARY_SEARCH` | Binary Search & Monotonic Search | 7 | 7 | 1 | **15** |
| `CONCEPT_SDE_TWO_POINTERS` | Two Pointers Technique | 4 | 1 | 0 | **5** |
| `CONCEPT_SDE_SLIDING_WINDOW` | Sliding Window & Monotonic Deque | 5 | 8 | 2 | **15** |
| `CONCEPT_SDE_LINKED_LISTS` | Linked Lists & Pointer Manipulation | 8 | 3 | 4 | **15** |
| `CONCEPT_SDE_STACKS` | Stacks & Monotonic Stack Applications | 6 | 9 | 0 | **15** |
| `CONCEPT_SDE_QUEUES_DEQUES` | Queues, Circular Buffers & Deques | 8 | 5 | 2 | **15** |
| `CONCEPT_SDE_RECURSION` | Recursion & Divide and Conquer | 11 | 3 | 1 | **15** |
| `CONCEPT_SDE_BACKTRACKING` | Backtracking & Combinatorial Search | 9 | 4 | 2 | **15** |
| `CONCEPT_SDE_BIT_MANIPULATION` | Bit Manipulation & Binary Representation | 6 | 6 | 3 | **15** |
| `CONCEPT_SDE_GREEDY` | Greedy Algorithms & Interval Scheduling | 1 | 1 | 1 | **3** |
| `CONCEPT_SDE_BINARY_TREES` | Binary Trees & Tree Traversals | 11 | 5 | 0 | **16** |
| `CONCEPT_SDE_BST` | Binary Search Trees & Balanced Trees | 11 | 2 | 2 | **15** |
| `CONCEPT_SDE_HEAPS` | Heaps & Priority Queues | 10 | 4 | 1 | **15** |
| `CONCEPT_SDE_TRIES` | Tries (Prefix Trees) | 2 | 6 | 2 | **10** |
| `CONCEPT_SDE_GRAPHS_TRAVERSAL` | Graphs: Representations, BFS, DFS & Topological Sort | 17 | 7 | 5 | **29** |
| `CONCEPT_SDE_GRAPHS_SHORTEST_MST` | Graphs: Shortest Paths & Minimum Spanning Trees | 10 | 2 | 3 | **15** |
| `CONCEPT_SDE_UNION_FIND` | Disjoint Set Union (Union-Find) | 2 | 4 | 4 | **10** |
| `CONCEPT_SDE_DP_FUNDAMENTALS` | Dynamic Programming Fundamentals (1D & Knapsack) | 5 | 1 | 9 | **15** |
| `CONCEPT_SDE_DP_2D_STRINGS` | 2D Dynamic Programming (LCS, Edit Distance & Grids) | 0 | 0 | 9 | **9** |
| `CONCEPT_SDE_INTERVIEW_PATTERNS` | Mixed Algorithmic Patterns & Complexity Trade-offs | 47 | 38 | 16 | **101** |
| `CONCEPT_SDE_OOP_LLD` | Object-Oriented Programming & Low-Level Design | 5 | 5 | 5 | **15** |
| `CONCEPT_SDE_DBMS` | DBMS: ER Model, Normalisation, ACID & Indexing | 11 | 6 | 1 | **18** |
| `CONCEPT_SDE_SQL` | SQL Queries, Joins, Aggregations & Window Functions | 10 | 5 | 0 | **15** |
| `CONCEPT_SDE_OS` | Operating Systems: Processes, Scheduling, Deadlocks & Memory | 21 | 7 | 16 | **44** |
| `CONCEPT_SDE_NETWORKS` | Computer Networks: OSI/TCP-IP, TCP/UDP, HTTP & DNS | 29 | 21 | 5 | **55** |
| `CONCEPT_SDE_SYSTEM_DESIGN_HLD` | High-Level System Design & Distributed Systems | 4 | 3 | 8 | **15** |
| `CONCEPT_SDE_BACKEND_DOCKER` | Backend APIs, Auth & Containers (Docker) | 7 | 7 | 1 | **15** |
| `CONCEPT_SDE_INTERVIEW_READINESS` | Engineering Best Practices & Technical Interview Readiness | 10 | 4 | 1 | **15** |
