# SDE Video Audit & Multi-Source Question Plan

## 1. Audit of All 105 SDE Videos (`sde/output/curriculum/02_phase_learning_content.csv`)

| Step | Video IDs | Topic & Resource Titles | Audited Canonical Concept(s) | Policy |
|---|---|---|---|---|
| 1 | `SDE-R01A`, `R01B`, `R01C` | Programming language (`Python for Beginners`, `CS50x`, `Java + DSA`) | `CONCEPT_SDE_PROGRAMMING_BASICS` | Publish with language coherence filter (`R01A` excludes C/C++ pointers; `R01C` excludes Python/C-only puzzles) |
| 2 | `SDE-R02A`–`R02C` | Git & GitHub | `CONCEPT_SDE_GIT_GITHUB` | Single-concept verified |
| 3 | `SDE-R03A`–`R03C` | DSA 1 – Complexity analysis (Big-O) | `CONCEPT_SDE_COMPLEXITY_ANALYSIS` | Strict Big-O/recurrence only (no unrelated recursion bleed) |
| 4 | `SDE-R04A`–`R04C` | DSA 2 – Arrays | `CONCEPT_SDE_ARRAYS_MATRICES` | Single-concept verified |
| 5 | `SDE-R05A`–`R05C` | DSA 3 – Strings | `CONCEPT_SDE_STRINGS` | Single-concept verified |
| 6 | `SDE-R06A`, `R06C` | DSA 4 – Hashing (`Data Structures playlist`, `Hashing problems`) | `CONCEPT_SDE_HASHING` | Single-concept verified (network CSMA collisions strictly excluded) |
| 6 | `SDE-R06B` | `NeetCode 150 – Arrays & Hashing` | `CONCEPT_SDE_HASHING`, `CONCEPT_SDE_ARRAYS_MATRICES` | Override: co-primary Arrays & Hashing |
| 7 | `SDE-R07A`–`R07C` | DSA 5 – Sorting | `CONCEPT_SDE_SORTING` | Single-concept verified |
| 8 | `SDE-R08A`–`R08C` | DSA 6 – Binary search | `CONCEPT_SDE_BINARY_SEARCH` | Single-concept verified |
| 9 | `SDE-R09A` | `Two Pointer and Sliding Window Playlist` | `CONCEPT_SDE_TWO_POINTERS`, `CONCEPT_SDE_SLIDING_WINDOW` | Override: playlist explicitly teaches both patterns |
| 9 | `SDE-R09B`, `R09C` | `Two pointers explained`, `Two pointer technique problems` | `CONCEPT_SDE_TWO_POINTERS` | Single-concept verified |
| 10 | `SDE-R10A`, `R10C` | `Sliding Window`, `NeetCode sliding window problems` | `CONCEPT_SDE_SLIDING_WINDOW` | Single-concept verified (TCP/SQL `WINDOW` strictly excluded) |
| 10 | `SDE-R10B` | `Two Pointer and Sliding Window Playlist` | `CONCEPT_SDE_SLIDING_WINDOW`, `CONCEPT_SDE_TWO_POINTERS` | Override: playlist explicitly teaches both patterns |
| 11 | `SDE-R11A`–`R11C` | DSA 9 – Linked lists | `CONCEPT_SDE_LINKED_LISTS` | Single-concept verified |
| 12 | `SDE-R12A`–`R12C` | DSA 10 – Stack | `CONCEPT_SDE_STACKS` | Single-concept verified |
| 13 | `SDE-R13A`–`R13C` | DSA 11 – Queue & deque | `CONCEPT_SDE_QUEUES_DEQUES` | Single-concept verified |
| 14 | `SDE-R14A`–`R14C` | DSA 12 – Recursion | `CONCEPT_SDE_RECURSION` | Single-concept verified |
| 15 | `SDE-R15A` | `Backtracking playlist` | `CONCEPT_SDE_BACKTRACKING` | Single-concept verified |
| 15 | `SDE-R15B`, `R15C` | `Recursion series (backtracking problems)`, `Recursion and backtracking` | `CONCEPT_SDE_BACKTRACKING`, `CONCEPT_SDE_RECURSION` | Override: explicitly covers both recursion & backtracking |
| 16 | `SDE-R16A`–`R16C` | DSA 14 – Bit manipulation | `CONCEPT_SDE_BIT_MANIPULATION` | Single-concept verified |
| 17 | `SDE-R17A`–`R17C` | DSA 15 – Greedy algorithms | `CONCEPT_SDE_GREEDY` | Single-concept verified |
| 18 | `SDE-R18A`–`R18C` | DSA 16 – Binary trees | `CONCEPT_SDE_BINARY_TREES` | Single-concept verified |
| 19 | `SDE-R19A`–`R19C` | DSA 17 – Binary search trees (BST) | `CONCEPT_SDE_BST` | Single-concept verified |
| 20 | `SDE-R20A`–`R20C` | DSA 18 – Heaps / priority queues | `CONCEPT_SDE_HEAPS` | Single-concept verified |
| 21 | `SDE-R21A`–`R21C` | DSA 19 – Tries | `CONCEPT_SDE_TRIES` | Single-concept verified |
| 22 | `SDE-R22A`–`R22C` | DSA 20 – Graphs: basics & traversal | `CONCEPT_SDE_GRAPHS_TRAVERSAL` | Single-concept verified |
| 23 | `SDE-R23A`–`R23C` | DSA 21 – Graphs: shortest paths & MST | `CONCEPT_SDE_GRAPHS_SHORTEST_MST` | Single-concept verified |
| 24 | `SDE-R24A`–`R24C` | DSA 22 – Union-Find (disjoint set) | `CONCEPT_SDE_UNION_FIND` | Single-concept verified |
| 25 | `SDE-R25A`–`R25C` | DSA 23 – Dynamic programming: fundamentals | `CONCEPT_SDE_DP_FUNDAMENTALS` | Single-concept verified |
| 26 | `SDE-R26A`–`R26C` | DSA 24 – DP: 2D, grids, strings, partitions | `CONCEPT_SDE_DP_2D_STRINGS` | Single-concept verified |
| 27 | `SDE-R27A`, `R27C` | `Blind 75 playlist`, `NeetCode coding solutions (150 set)` | *(none — broad mixed collections)* | **Unpublished** (`is_published=false`, not padded with random Qs) |
| 27 | `SDE-R27B` | `Sliding Window (pattern revision)` | `CONCEPT_SDE_SLIDING_WINDOW` | Override: video explicitly focuses on Sliding Window |
| 28 | `SDE-R28A`–`R28C` | OOP & Low-Level Design (`LLD course`, `GoF design patterns`, `LLD problems`) | `CONCEPT_SDE_OOP_LLD` | Single-concept verified (OS/kernel items excluded) |
| 29 | `SDE-R29A`–`R29C` | DBMS concepts | `CONCEPT_SDE_DBMS` | Single-concept verified |
| 30 | `SDE-R30A`–`R30C` | SQL | `CONCEPT_SDE_SQL` | Single-concept verified |
| 31 | `SDE-R31A`–`R31C` | Operating systems | `CONCEPT_SDE_OS` | Single-concept verified |
| 32 | `SDE-R32A`–`R32C` | Computer networks | `CONCEPT_SDE_NETWORKS` | Single-concept verified |
| 33 | `SDE-R33A`–`R33C` | System design (HLD) | `CONCEPT_SDE_SYSTEM_DESIGN_HLD` | Single-concept verified |
| 34 | `SDE-R34A`–`R34C` | Backend development & Docker | `CONCEPT_SDE_BACKEND_DOCKER` | Single-concept verified |
| 35 | `SDE-R35A`–`R35C` | Mock interviews & behavioural prep / `How I would learn LeetCode` | *(none — behavioural / career advice)* | **Unpublished** (`is_published=false`, not padded) |

## 2. Permissive Sources & Verification Plan

- **Retained Openly Licensed Datasets (Cached):**
  - `OpenDSA/OpenDSA` (`MIT`): Sorting, Trees, Binary Search, Recursion, Hashing, Linked Lists, Stacks, Queues, Complexity, Graphs.
  - `tuandunghcmut/coding-mcq-reasoning` (`MIT`): Python/C++/Java, Arrays, Strings, Trees, Graphs, DP, SQL.
  - `cais/mmlu` (`MIT`): CS Security, High-School & College CS.
  - `gabrieljimenez/epfl-computer-science-mcqa` (`CC BY 4.0`): University Algorithms, Systems, Databases.
  - `Open Trivia Database` (`CC BY-SA 4.0`): General CS fundamentals.
  - `CS-Bench (PRIS-NLP)` (`CC BY-NC 4.0`): DSA, OS, Computer Networks (strictly filtered through word-boundary + LLM relevance >= 0.78).
- **Removed:**
  - `Ebazhanov/linkedin-skill-assessments-quizzes` (`AGPL-3.0` / unclear upstream LinkedIn assessment copyright) — completely removed.
- **Verified Gap Generation (`generated=True`):**
  - Used for coding patterns & engineering concepts lacking sufficient open verified MCQs (`Two Pointers`, `Sliding Window`, `Tries`, `Greedy`, `Union-Find`, `Git`, `OOP/LLD`, `System Design HLD`, `Backend/Docker`, `DP`, `Binary Search`, `Heaps`, etc.), verified by isolated Python execution (for code/trace items) + independent blind-solver LLM consensus (all items).
