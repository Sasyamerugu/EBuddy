# SDE Video MCQ Ingestion & Verification Report

*Updated at 2026-12-03T18:41:04+00:00 by `scripts/fill_step_pools.py`.*

## 1. Question Bank Summary
- **Total active SDE MCQs stored:** 509 (sourced: 321, verified generated: 188, `explanation_generated=true`: 4)

## 2. Counts by Source & Licence
| Source (Licence) | Count |
|---|---|
| coding-mcq-reasoning (HuggingFace) (MIT) | 214 |
| EBuddy Concept Assessment Bank (CC BY 4.0 (Generated)) | 188 |
| OpenDSA (Virginia Tech) (MIT) | 100 |
| CS-Bench (PRIS-NLP) (CC BY-NC 4.0) | 4 |
| Open Trivia Database (Category 18: Computers) (CC BY-SA 4.0) | 3 |

## 3. Counts per Concept, Difficulty & Provenance
| Concept ID | Concept Name | Easy | Medium | Hard | Sourced | Generated | Total |
|---|---|---|---|---|---|---|---|
| `CONCEPT_SDE_PROGRAMMING_BASICS` | Programming Language Fundamentals & OOP Basics | 6 | 6 | 8 | 18 | 2 | **20** |
| `CONCEPT_SDE_GIT_GITHUB` | Git & Version Control Workflows | 12 | 3 | 1 | 13 | 3 | **16** |
| `CONCEPT_SDE_COMPLEXITY_ANALYSIS` | Asymptotic Complexity Analysis (Big-O) | 5 | 2 | 10 | 17 | 0 | **17** |
| `CONCEPT_SDE_ARRAYS_MATRICES` | Arrays, Prefix Sums & 2D Matrices | 4 | 4 | 10 | 14 | 4 | **18** |
| `CONCEPT_SDE_STRINGS` | Strings & Pattern Matching | 2 | 3 | 11 | 12 | 4 | **16** |
| `CONCEPT_SDE_HASHING` | Hashing, Hash Maps & Hash Sets | 12 | 3 | 1 | 14 | 2 | **16** |
| `CONCEPT_SDE_SORTING` | Sorting Algorithms & Stability | 10 | 3 | 2 | 15 | 0 | **15** |
| `CONCEPT_SDE_BINARY_SEARCH` | Binary Search & Monotonic Search | 5 | 5 | 10 | 9 | 11 | **20** |
| `CONCEPT_SDE_TWO_POINTERS` | Two Pointers Technique | 6 | 6 | 4 | 0 | 16 | **16** |
| `CONCEPT_SDE_SLIDING_WINDOW` | Sliding Window & Monotonic Deque | 6 | 6 | 4 | 2 | 14 | **16** |
| `CONCEPT_SDE_LINKED_LISTS` | Linked Lists & Pointer Manipulation | 9 | 4 | 5 | 15 | 3 | **18** |
| `CONCEPT_SDE_STACKS` | Stacks & Monotonic Stack Applications | 8 | 5 | 5 | 15 | 3 | **18** |
| `CONCEPT_SDE_QUEUES_DEQUES` | Queues, Circular Buffers & Deques | 8 | 5 | 2 | 9 | 6 | **15** |
| `CONCEPT_SDE_RECURSION` | Recursion & Divide and Conquer | 10 | 4 | 2 | 12 | 4 | **16** |
| `CONCEPT_SDE_BACKTRACKING` | Backtracking & Combinatorial Search | 5 | 7 | 4 | 4 | 12 | **16** |
| `CONCEPT_SDE_BIT_MANIPULATION` | Bit Manipulation & Binary Representation | 2 | 3 | 11 | 15 | 1 | **16** |
| `CONCEPT_SDE_GREEDY` | Greedy Algorithms & Interval Scheduling | 6 | 6 | 3 | 0 | 15 | **15** |
| `CONCEPT_SDE_BINARY_TREES` | Binary Trees & Tree Traversals | 3 | 6 | 6 | 15 | 0 | **15** |
| `CONCEPT_SDE_BST` | Binary Search Trees & Balanced Trees | 4 | 4 | 7 | 12 | 3 | **15** |
| `CONCEPT_SDE_HEAPS` | Heaps & Priority Queues | 5 | 4 | 6 | 13 | 2 | **15** |
| `CONCEPT_SDE_TRIES` | Tries (Prefix Trees) | 6 | 6 | 3 | 2 | 13 | **15** |
| `CONCEPT_SDE_GRAPHS_TRAVERSAL` | Graphs: Representations, BFS, DFS & Topological Sort | 10 | 1 | 5 | 15 | 1 | **16** |
| `CONCEPT_SDE_GRAPHS_SHORTEST_MST` | Graphs: Shortest Paths & Minimum Spanning Trees | 5 | 6 | 6 | 11 | 6 | **17** |
| `CONCEPT_SDE_UNION_FIND` | Disjoint Set Union (Union-Find) | 5 | 6 | 5 | 6 | 10 | **16** |
| `CONCEPT_SDE_DP_FUNDAMENTALS` | Dynamic Programming Fundamentals (1D & Knapsack) | 6 | 6 | 4 | 10 | 6 | **16** |
| `CONCEPT_SDE_DP_2D_STRINGS` | 2D Dynamic Programming (LCS, Edit Distance & Grids) | 6 | 6 | 4 | 3 | 13 | **16** |
| `CONCEPT_SDE_INTERVIEW_PATTERNS` | Mixed Algorithmic Patterns & Complexity Trade-offs | 0 | 0 | 0 | 0 | 0 | **0** |
| `CONCEPT_SDE_OOP_LLD` | Object-Oriented Programming & Low-Level Design | 11 | 4 | 1 | 14 | 2 | **16** |
| `CONCEPT_SDE_DBMS` | DBMS: ER Model, Normalisation, ACID & Indexing | 6 | 3 | 7 | 15 | 1 | **16** |
| `CONCEPT_SDE_SQL` | SQL Queries, Joins, Aggregations & Window Functions | 11 | 3 | 3 | 15 | 2 | **17** |
| `CONCEPT_SDE_OS` | Operating Systems: Processes, Scheduling, Deadlocks & Memory | 5 | 5 | 6 | 14 | 2 | **16** |
| `CONCEPT_SDE_NETWORKS` | Computer Networks: OSI/TCP-IP, TCP/UDP, HTTP & DNS | 5 | 3 | 7 | 14 | 1 | **15** |
| `CONCEPT_SDE_SYSTEM_DESIGN_HLD` | High-Level System Design & Distributed Systems | 6 | 6 | 4 | 3 | 13 | **16** |
| `CONCEPT_SDE_BACKEND_DOCKER` | Backend APIs, Auth & Containers (Docker) | 6 | 6 | 4 | 3 | 13 | **16** |
| `CONCEPT_SDE_INTERVIEW_READINESS` | Engineering Best Practices & Technical Interview Readiness | 2 | 0 | 1 | 3 | 0 | **3** |
