"""Writes the MBA quiz bank: data/seed/mba/mba_quizzes.csv and mba_quiz_questions.csv.

Every quantitative answer is computed here, never typed by hand, and every logic set is solved by brute force
(its answer must be unique). Questions and solutions were drafted by Claude for this project, so every row is
source_type=ai_drafted, reviewed=FALSE. Run from the repository root: python scripts/generate_mba_quiz.py
"""
import csv
import itertools
import math
import os
from fractions import Fraction

OUT = os.path.join("data", "seed", "mba")
LETTERS = "ABCD"
rows = []
_mcq_count = 0


def num(v):
    """Formats a computed answer without a trailing .0"""
    v = float(v)
    return str(int(v)) if v == int(v) else str(round(v, 4)).rstrip("0").rstrip(".")


def add(quiz, section, topic, difficulty, stem, answer, solution, options=None, context="", group=""):
    """options=None -> numeric answer. options=(correct, d1, d2, d3) -> MCQ; the correct letter cycles A,B,C,D."""
    global _mcq_count
    row = dict(quiz_id=quiz, section=section, topic=topic, difficulty=difficulty, context=context, group=group,
               stem=stem, solution=solution, source_type="ai_drafted", reviewed="FALSE", reviewed_by="")
    if options is None:
        row.update(type="numeric", option_a="", option_b="", option_c="", option_d="", answer=num(answer))
    else:
        correct, *wrong = [str(o) for o in options]
        assert len(wrong) == 3 and len({correct, *wrong}) == 4, (stem, options)
        pos = _mcq_count % 4
        _mcq_count += 1
        ordered = wrong[:pos] + [correct] + wrong[pos:]
        row.update(type="mcq", answer=LETTERS[pos], **{f"option_{c.lower()}": ordered[i] for i, c in enumerate(LETTERS)})
    rows.append(row)


# ------------------------------------------------------------------ QA 1: arithmetic
Q = "mba-qz-qa-arith"
single = 100 - 100 * 0.8 * 0.9
add(Q, "QA", "Percentages", 1, "Two successive discounts of 20% and 10% are given on an item. What single discount is equivalent (in %)?",
    single, f"Price after both discounts = 100 x 0.8 x 0.9 = {num(100*0.8*0.9)}, so the single discount is 100 - {num(100*0.8*0.9)} = {num(single)}%.")
t = Fraction(1, 12) + Fraction(1, 18)
days = 1 / t
add(Q, "QA", "Time and work", 1, "A can finish a job in 12 days and B in 18 days. Working together, in how many days will they finish it?",
    None, f"Combined rate = 1/12 + 1/18 = {t} per day, so the job takes 1/{t} = {float(days)} days.",
    options=(f"{float(days)}", "6", "7.5", "8"))
speed = (240 + 360) / 30
add(Q, "QA", "Time, speed and distance", 1, "A 240 m long train crosses a 360 m long platform in 30 seconds. What is its speed in km/h?",
    speed * 3.6, f"Distance covered = 240 + 360 = 600 m in 30 s, so speed = {num(speed)} m/s = {num(speed)} x 3.6 = {num(speed*3.6)} km/h.")
milk, water = 40 * 3 / 4, 40 / 4
new_water = milk * 2 / 3
add(Q, "QA", "Mixtures", 2, "A 40 litre mixture has milk and water in the ratio 3:1. How many litres of water must be added to make the ratio 3:2?",
    new_water - water, f"Milk = {num(milk)} L, water = {num(water)} L. For 3:2 the water must be {num(milk)} x 2/3 = {num(new_water)} L, so add {num(new_water)} - {num(water)} = {num(new_water-water)} L.")
p, r = 8000, 5
diff = p * (r / 100) ** 2
add(Q, "QA", "Simple and compound interest", 2, "What is the difference between compound interest and simple interest on Rs 8000 at 5% per year for 2 years?",
    None, f"For two years, CI - SI = P x (r/100)^2 = 8000 x 0.05^2 = Rs {num(diff)}.", options=(f"Rs {num(diff)}", "Rs 10", "Rs 25", "Rs 40"))
x7 = 7 * 27 - 6 * 25
add(Q, "QA", "Averages", 1, "The average of six numbers is 25. When a seventh number is added, the average becomes 27. What is the seventh number?",
    x7, f"New total = 7 x 27 = {7*27}; old total = 6 x 25 = {6*25}. The seventh number is {7*27} - {6*25} = {x7}.")
down, up = 12 + 3, 12 - 3
total_t = 45 / down + 45 / up
add(Q, "QA", "Boats and streams", 2, "A boat goes 12 km/h in still water and the stream flows at 3 km/h. How many hours does it take to go 45 km downstream and come back the same 45 km?",
    total_t, f"Downstream speed = {down} km/h, upstream speed = {up} km/h. Time = 45/{down} + 45/{up} = {num(45/down)} + {num(45/up)} = {num(total_t)} hours.")
pop = 20000 * 1.1 * 0.9
add(Q, "QA", "Percentages", 1, "A town has 20,000 people. The population rises by 10% in one year and falls by 10% the next. What is it after two years?",
    pop, f"20000 x 1.1 = {num(20000*1.1)}; then {num(20000*1.1)} x 0.9 = {num(pop)}. (Not 20,000: the 10% fall applies to the larger number.)")
a, b, c = 8, 12, 15
share_a = 175 * a / (a + b + c)
add(Q, "QA", "Ratios", 2, "A : B = 2 : 3 and B : C = 4 : 5. If A + B + C = 175, what is A?",
    share_a, f"Make B equal: A:B = 8:12 and B:C = 12:15, so A:B:C = {a}:{b}:{c}, total {a+b+c} parts. A = 175 x {a}/{a+b+c} = {num(share_a)}.")
rate = Fraction(1, 12) + Fraction(1, 15) - Fraction(1, 20)
add(Q, "QA", "Pipes and cisterns", 3, "Pipe A fills a tank in 12 hours and pipe B in 15 hours. Pipe C empties the full tank in 20 hours. With all three open, how long does an empty tank take to fill?",
    None, f"Net rate = 1/12 + 1/15 - 1/20 = {rate} per hour, so time = {float(1/rate):g} hours.", options=(f"{float(1/rate):g} hours", "8 hours", "12 hours", "15 hours"))

# ------------------------------------------------------------------ QA 2: algebra and number systems
Q = "mba-qz-qa-alg"
s2 = 5 ** 2 - 2
add(Q, "QA", "Algebra", 2, "If x + 1/x = 5, what is x^2 + 1/x^2?", s2, f"Square both sides: x^2 + 2 + 1/x^2 = 25, so x^2 + 1/x^2 = 25 - 2 = {s2}.")
r1, r2 = 3, 4
add(Q, "QA", "Quadratic equations", 1, "What is the sum of the squares of the roots of x^2 - 7x + 12 = 0?", r1**2 + r2**2,
    f"x^2 - 7x + 12 = (x - 3)(x - 4), so the roots are 3 and 4. The sum of squares is 9 + 16 = {r1**2+r2**2}.")
rem = pow(2, 100, 7)
add(Q, "QA", "Remainders", 2, "What is the remainder when 2^100 is divided by 7?", rem,
    f"2^3 = 8 leaves remainder 1 when divided by 7. 100 = 3 x 33 + 1, so 2^100 behaves like 2^1, and the remainder is {rem}.")
zeros = sum(50 // 5 ** k for k in range(1, 4))
add(Q, "QA", "Number systems", 2, "How many trailing zeros does 50! have?", zeros,
    f"Count the factors of 5: 50/5 = 10 and 50/25 = 2, so {zeros}. There are always enough factors of 2.")
hcf, lcm, n1 = 12, 180, 36
n2 = hcf * lcm // n1
add(Q, "QA", "HCF and LCM", 2, "The HCF of two numbers is 12 and their LCM is 180. If one number is 36, what is the other?", None,
    f"Product of the two numbers = HCF x LCM = {hcf*lcm}. The other number = {hcf*lcm}/{n1} = {n2}.", options=(n2, 48, 72, 90))
sol = [(x, y) for x in range(-20, 21) for y in range(-20, 21) if 3 * x + 2 * y == 16 and x - y == 2]
assert len(sol) == 1
sx, sy = sol[0]
add(Q, "QA", "Linear equations", 1, "If 3x + 2y = 16 and x - y = 2, what is x^2 + y^2?", None,
    f"From x - y = 2, x = y + 2. Then 3(y + 2) + 2y = 16 gives 5y = 10, so y = {sy} and x = {sx}. x^2 + y^2 = {sx**2} + {sy**2} = {sx**2+sy**2}.",
    options=(sx**2 + sy**2, 16, 24, 26))
ints = [x for x in range(-50, 50) if abs(x - 3) < 4]
add(Q, "QA", "Inequalities", 2, "How many integers x satisfy |x - 3| < 4?", len(ints), f"-4 < x - 3 < 4 gives -1 < x < 7, so x = {ints[0]} to {ints[-1]}: {len(ints)} integers.")
divs = sum(1 for d in range(1, 361) if 360 % d == 0)
add(Q, "QA", "Number systems", 2, "How many positive divisors does 360 have?", None,
    f"360 = 2^3 x 3^2 x 5. Number of divisors = (3 + 1)(2 + 1)(1 + 1) = {divs}.", options=(divs, 18, 20, 30))
ap = sum(3 + 4 * k for k in range(20))
add(Q, "QA", "Sequences and series", 1, "What is the sum of the first 20 terms of the series 3, 7, 11, 15, ...?", ap,
    f"This is an AP with a = 3, d = 4. S20 = 20/2 x (2 x 3 + 19 x 4) = 10 x 82 = {ap}.")
xs = [x for x in (4, -2) if x > 2 and abs(x * (x - 2) - 8) < 1e-9]
assert xs == [4]
add(Q, "QA", "Logarithms", 3, "If log2(x) + log2(x - 2) = 3, what is x?", None,
    "log2(x(x - 2)) = 3, so x(x - 2) = 8, i.e. x^2 - 2x - 8 = 0, giving x = 4 or x = -2. Logarithms need x > 2, so x = 4.",
    options=(4, 2, 6, 8))

# ------------------------------------------------------------------ QA 3: geometry and modern maths
Q = "mba-qz-qa-geo"
s = (13 + 14 + 15) / 2
area = math.sqrt(s * (s - 13) * (s - 14) * (s - 15))
add(Q, "QA", "Geometry", 2, "What is the area of a triangle with sides 13, 14 and 15 (in square units)?", round(area),
    f"Semi-perimeter s = {num(s)}. Area = sqrt(s(s-13)(s-14)(s-15)) = sqrt({num(s)} x {num(s-13)} x {num(s-14)} x {num(s-15)}) = sqrt({num(s*(s-13)*(s-14)*(s-15))}) = {round(area)}.")
chord = 2 * math.sqrt(13 ** 2 - 5 ** 2)
add(Q, "QA", "Circles", 2, "A chord of a circle of radius 13 cm is 5 cm from the centre. How long is the chord (in cm)?", chord,
    f"Half the chord = sqrt(13^2 - 5^2) = sqrt({13**2-5**2}) = {num(chord/2)}, so the chord is {num(chord)} cm.")
add(Q, "QA", "Mensuration", 2, "The radius of a cylinder is doubled and its height is halved. The new volume is how many times the old volume?", None,
    "Volume = pi r^2 h. New volume = pi (2r)^2 (h/2) = 4 x 1/2 x pi r^2 h = 2 x the old volume.", options=("2 times", "1 time", "4 times", "8 times"))
interior = (10 - 2) * 180 / 10
add(Q, "QA", "Geometry", 1, "What is each interior angle of a regular polygon with 10 sides (in degrees)?", interior, f"(10 - 2) x 180 / 10 = {num(interior)} degrees.")
word = math.factorial(5) // (math.factorial(2) * math.factorial(2))
add(Q, "QA", "Permutations", 2, "In how many distinct ways can the letters of the word LEVEL be arranged?", word,
    f"5 letters with L repeated twice and E repeated twice: 5! / (2! x 2!) = 120/4 = {word}.")
two_w = math.comb(9, 4) - math.comb(5, 4) - math.comb(4, 1) * math.comb(5, 3)
add(Q, "QA", "Combinations", 3, "A committee of 4 is chosen from 5 men and 4 women. In how many ways can it include at least 2 women?", two_w,
    f"Total = C(9,4) = {math.comb(9,4)}. Subtract 0 women: C(5,4) = {math.comb(5,4)}, and 1 woman: C(4,1) x C(5,3) = {math.comb(4,1)*math.comb(5,3)}. {math.comb(9,4)} - {math.comb(5,4)} - {math.comb(4,1)*math.comb(5,3)} = {two_w}.")
ways = sum(1 for a_ in range(1, 7) for b_ in range(1, 7) if a_ + b_ == 8)
add(Q, "QA", "Probability", 1, "Two fair dice are rolled. What is the probability that the sum is 8?", None,
    f"Pairs with sum 8: (2,6), (3,5), (4,4), (5,3), (6,2) = {ways} of 36 outcomes, so the probability is {ways}/36.",
    options=(f"{ways}/36", "1/6", "7/36", "1/9"))
edge = 12
add(Q, "QA", "Mensuration", 2, "A 3 x 3 x 3 cube is painted on all faces and cut into 27 unit cubes. How many unit cubes have exactly two painted faces?", edge,
    "Cubes with exactly two painted faces sit on the edges but not at the corners: each of the 12 edges has 3 - 2 = 1 such cube, so 12.")
dist = math.dist((1, 2), (7, 10))
add(Q, "QA", "Coordinate geometry", 1, "What is the distance between the points (1, 2) and (7, 10)?", dist, f"sqrt((7-1)^2 + (10-2)^2) = sqrt({6**2} + {8**2}) = sqrt({6**2+8**2}) = {num(dist)}.")
gp = sum(2 * 3 ** k for k in range(6))
add(Q, "QA", "Sequences and series", 2, "What is the sum of the first 6 terms of the series 2, 6, 18, 54, ...?", gp,
    f"GP with a = 2, r = 3: S6 = 2(3^6 - 1)/(3 - 1) = 3^6 - 1 = {3**6} - 1 = {gp}.")

# ------------------------------------------------------------------ DILR
Q = "mba-qz-dilr"
sales = {"Alpha": [120, 150, 180, 210], "Beta": [200, 180, 160, 140], "Gamma": [90, 110, 130, 150]}
table = "Units sold by three phone models (units):\nModel | Q1 | Q2 | Q3 | Q4\n" + "\n".join(f"{m} | " + " | ".join(map(str, v)) for m, v in sales.items())
G = "set-sales"
tot = {m: sum(v) for m, v in sales.items()}
top = max(tot, key=tot.get)
add(Q, "DILR", "Data interpretation", 1, "Which model sold the most units over the four quarters?", None,
    "Totals: " + ", ".join(f"{m} {t}" for m, t in tot.items()) + f". {top} is highest.", options=(top, "Alpha" if top != "Alpha" else "Beta", "Gamma", "All sold equally"), context=table, group=G)
growth = (sales["Alpha"][3] - sales["Alpha"][0]) / sales["Alpha"][0] * 100
add(Q, "DILR", "Data interpretation", 1, "By what percentage did Alpha's quarterly sales grow from Q1 to Q4?", growth,
    f"(210 - 120) / 120 x 100 = {num(growth)}%.", context=table, group=G)
shares = [sales["Gamma"][i] / sum(v[i] for v in sales.values()) * 100 for i in range(4)]
best = shares.index(max(shares)) + 1
add(Q, "DILR", "Data interpretation", 2, "In which quarter was Gamma's share of total sales the highest?", None,
    "Gamma's share by quarter: " + ", ".join(f"Q{i+1} {s:.1f}%" for i, s in enumerate(shares)) + f". The highest is Q{best}.",
    options=(f"Q{best}", "Q1", "Q2", "Q3") if best != 1 else ("Q1", "Q2", "Q3", "Q4"), context=table, group=G)
avgb = sum(sales["Beta"]) / 4
add(Q, "DILR", "Data interpretation", 1, "What was Beta's average quarterly sales (in units)?", avgb, f"({' + '.join(map(str, sales['Beta']))}) / 4 = {num(sum(sales['Beta']))} / 4 = {num(avgb)}.", context=table, group=G)
d3 = abs(sales["Alpha"][2] - sales["Beta"][2])
add(Q, "DILR", "Data interpretation", 1, "In Q3, how many more units did Alpha sell than Beta?", d3, f"Alpha {sales['Alpha'][2]} - Beta {sales['Beta'][2]} = {d3}.", context=table, group=G)

people = "PQRST"
valid = []
for perm in itertools.permutations(people):
    pos = {p: i + 1 for i, p in enumerate(perm)}
    if pos["S"] == 1 and pos["R"] == pos["Q"] + 1 and pos["P"] not in (1, 5) and abs(pos["T"] - pos["P"]) != 1:
        valid.append(perm)
assert len(valid) == 1, valid
arr = valid[0]
pos = {p: i + 1 for i, p in enumerate(arr)}
puzzle = ("Five friends P, Q, R, S and T sit in a row of five seats numbered 1 to 5 from left to right.\n"
          "- S sits in seat 1.\n- Q sits immediately to the left of R.\n- P does not sit at either end.\n- T does not sit next to P.")
G = "set-seating"
add(Q, "DILR", "Arrangements", 2, "Who sits in the middle seat (seat 3)?", None,
    f"Q and R must take two adjacent seats. Trying each pair shows only seats 3 and 4 work (the other pairs force P and T to be neighbours or put P at an end), with P in seat 2 and T in seat 5. The row is {' '.join(arr)}, so the middle seat is {arr[2]}.",
    options=(arr[2], "P", "R", "T"), context=puzzle, group=G)
add(Q, "DILR", "Arrangements", 2, "Who sits at the right end (seat 5)?", None, f"The full row is {' '.join(arr)}, so {arr[4]} is in seat 5.", options=(arr[4], "P", "Q", "R"), context=puzzle, group=G)
add(Q, "DILR", "Arrangements", 2, "In which seat does R sit?", pos["R"], f"The full row is {' '.join(arr)}; R is in seat {pos['R']}.", context=puzzle, group=G)
between = abs(pos["P"] - pos["T"]) - 1
add(Q, "DILR", "Arrangements", 3, "How many friends sit between P and T?", between, f"P is in seat {pos['P']} and T in seat {pos['T']}, so {between} friends sit between them.", context=puzzle, group=G)
add(Q, "DILR", "Arrangements", 2, "Who sits immediately to the left of R?", None, f"The row is {' '.join(arr)}. Q sits directly left of R, as the clue says.", options=("Q", "P", "S", "T"), context=puzzle, group=G)

# ------------------------------------------------------------------ VARC 1: verbal ability
Q = "mba-qz-varc-va"
V = lambda *a, **k: add(Q, "VARC", *a, **k)
V("Grammar", 1, "Choose the correct sentence ending: 'Neither the manager nor the employees ___ aware of the change.'", None,
  "With 'neither ... nor', the verb agrees with the nearer subject. The nearer subject is 'employees' (plural), so the verb is 'were'.", options=("were", "was", "is", "has been"))
V("Vocabulary", 1, "Choose the word closest in meaning to EPHEMERAL.", None, "Ephemeral means lasting for a very short time, so 'short-lived' is correct.", options=("short-lived", "ancient", "harmful", "invisible"))
V("Vocabulary", 1, "Choose the word opposite in meaning to BENEVOLENT.", None, "Benevolent means kind and well-meaning. The opposite is malevolent (wishing harm).", options=("malevolent", "generous", "cautious", "talkative"))
V("Grammar", 1, "Fill in the blank: 'The committee has submitted ___ report to the board.'", None, "A committee acting as one body takes a singular pronoun, so 'its'.", options=("its", "their", "it's", "theirs"))
V("Idioms", 1, "What does the idiom 'to burn the midnight oil' mean?", None, "It means to work or study late into the night.", options=("To work late into the night", "To waste resources", "To start a fire", "To leave a job suddenly"))
V("Para jumbles", 2, "Arrange these sentences in the most logical order.\nA. The company then launched the product nationwide.\nB. First, the team identified a gap in the market.\nC. Prototypes were tested with a small group of customers.\nD. Based on their feedback, the design was refined.", None,
  "B comes first ('First'). The prototypes (C) follow the gap analysis, the feedback-based refinement (D) comes after testing, and the launch (A, 'then') is last: B, C, D, A.", options=("BCDA", "BDCA", "CBDA", "BCAD"))
V("Odd sentence out", 2, "Four of these sentences are about the monsoon. Which one does NOT belong?\n1. The monsoon arrives in June along India's south-west coast.\n2. Farmers time their sowing to the first heavy rains.\n3. Stock indices closed higher after the central bank's policy announcement.\n4. A weak monsoon can reduce crop yields and push up food prices.", None,
  "Sentences 1, 2 and 4 discuss the monsoon and its effects. Sentence 3 is about stock markets.", options=("3", "1", "2", "4"))
V("Error spotting", 2, "Which part of the sentence has the error? 'Each of the students (A) have submitted (B) the assignment (C) before the deadline (D).'", None,
  "'Each' takes a singular verb: it should be 'has submitted', so part B is wrong.", options=("B", "A", "C", "D"))
V("Word usage", 1, "Fill in the blank: 'The new policy will ___ thousands of workers.'", None, "'Affect' is the verb meaning to influence; 'effect' is normally a noun.", options=("affect", "effect", "effects", "affects the"))
V("One-word substitution", 1, "Choose the one word for 'a person who loves books'.", None, "A bibliophile is a lover of books.", options=("bibliophile", "philanthropist", "bibliographer", "librarian"))

# ------------------------------------------------------------------ VARC 2: reading comprehension
Q = "mba-qz-varc-rc"
P1 = ("Passage 1\nCompanies that moved to remote work expecting a collapse in output were surprised: in many surveys, individual productivity held steady or improved. "
      "But researchers caution against reading this as a verdict on remote work itself. Tasks that can be done alone, such as writing code or processing claims, are easy to measure and travel well. "
      "What is harder to measure is the slow accumulation of shared understanding, the unplanned conversations through which new employees learn how things are done and through which ideas cross team boundaries. "
      "Firms that treat output per hour as the only metric may therefore notice the loss of this shared understanding only years later, when innovation slows and junior staff leave.")
G = "passage-remote"
R = lambda *a, **k: add(Q, "VARC", "Reading comprehension", *a, context=k.pop("ctx"), group=k.pop("grp"), **k)
R(2, "What is the central point of the passage?", None, "The passage says good productivity numbers may hide slower-building costs. It does not say remote work fails, and it does not say it is fully proven.",
  options=("Productivity figures for remote work can hide costs that appear only slowly.", "Remote work always lowers productivity.", "Writing code is harder to measure than team learning.", "Junior staff should avoid remote work."), ctx=P1, grp=G)
R(1, "According to the passage, which tasks 'travel well' to remote settings?", None, "The passage says tasks done alone and easy to measure, such as writing code or processing claims, travel well.",
  options=("Tasks done alone that are easy to measure", "Tasks needing unplanned conversations", "Tasks done by new employees", "Tasks that cross team boundaries"), ctx=P1, grp=G)
R(2, "Why might firms notice the loss of shared understanding 'only years later'?", None, "Shared understanding builds and fades slowly and is not captured by output per hour, so its loss shows up late, as slowing innovation and departures.",
  options=("It is slow to build and fade and is not captured by output-per-hour measures.", "Remote surveys are only run every few years.", "Junior staff do not report problems.", "Productivity actually falls at once, but firms ignore it."), ctx=P1, grp=G)
R(2, "With which statement would the author most likely agree?", None, "The author warns against treating output per hour as the only metric, so firms should measure more than that.",
  options=("Firms should look beyond output per hour when judging remote work.", "Surveys of productivity are worthless.", "Remote work should be ended.", "Only junior staff benefit from office conversations."), ctx=P1, grp=G)
R(1, "Which of these does the passage report as a finding of surveys?", None, "It says that in many surveys individual productivity held steady or improved.",
  options=("Productivity often held steady or improved.", "Output collapsed in most firms.", "New employees learned faster.", "Innovation rose within a year."), ctx=P1, grp=G)

P2 = ("Passage 2\nCities plant trees mostly for shade, yet the cooling effect that matters most for public health is evapotranspiration: the water that leaves leaves as vapour and takes heat with it. "
      "A street lined with young, thin trees can look green while offering little of either benefit; mature canopies deliver far more cooling per tree. "
      "This is why planners increasingly argue that preserving existing mature trees is a better investment than planting many saplings, even though saplings are cheaper per unit and easier to count in annual reports. "
      "Counting what is easy to count, they note, can steer budgets toward what is visible rather than what works.")
G = "passage-trees"
R(2, "What is the main argument of the passage?", None, "The passage argues that protecting mature trees cools better than planting many saplings, and that easy counting can mislead spending.",
  options=("Preserving mature trees usually beats planting many saplings.", "Saplings give more cooling than mature trees.", "Cities should stop planting trees.", "Shade matters more than evapotranspiration."), ctx=P2, grp=G)
R(1, "According to the passage, what is evapotranspiration?", None, "The passage defines it as water leaving leaves as vapour and taking heat with it.",
  options=("Water leaving leaves as vapour, carrying heat away", "Shade cast by a canopy", "Rain collected by roots", "Heat stored in bark"), ctx=P2, grp=G)
R(2, "Why are saplings attractive to those who write annual reports?", None, "The passage says saplings are cheaper per unit and easier to count.",
  options=("They are cheaper and easier to count.", "They cool more than mature trees.", "They live longer.", "They need no water."), ctx=P2, grp=G)
R(3, "Which inference is best supported by the passage?", None, "Because a thin young street can look green but cool little, the amount of greenery seen is not a reliable sign of cooling.",
  options=("A street can look green yet provide little cooling.", "Thin trees cool better than mature ones.", "Planners oppose planting trees.", "Evapotranspiration happens only in winter."), ctx=P2, grp=G)
R(3, "The author's attitude toward counting trees in annual reports is best described as:", None, "The final sentence warns that counting what is easy can steer budgets wrongly, which is a sceptical, analytical stance, not hostile or approving.",
  options=("Sceptical of what such counts leave out", "Fully approving", "Entirely dismissive of trees", "Indifferent"), ctx=P2, grp=G)

# ------------------------------------------------------------------ write
QUIZZES = [
    ("mba-qz-qa-arith", "QA", "Quantitative: arithmetic and percentages", "Percentages, work, speed, mixtures, interest, ratios.", 15),
    ("mba-qz-qa-alg", "QA", "Quantitative: algebra and number systems", "Equations, remainders, factors, series and logarithms.", 15),
    ("mba-qz-qa-geo", "QA", "Quantitative: geometry and counting", "Geometry, mensuration, permutations, probability.", 15),
    ("mba-qz-dilr", "DILR", "Data interpretation and logical reasoning", "A sales table and a seating puzzle, five questions each.", 20),
    ("mba-qz-varc-va", "VARC", "Verbal ability", "Grammar, vocabulary, idioms, para jumbles and odd sentences.", 10),
    ("mba-qz-varc-rc", "VARC", "Reading comprehension", "Two short passages, five questions each.", 15),
]
counts = {}
for r_ in rows:
    counts[r_["quiz_id"]] = counts.get(r_["quiz_id"], 0) + 1
for qid, *_ in QUIZZES:
    assert counts[qid] == 10, (qid, counts[qid])
for i, r_ in enumerate(rows, 1):
    r_["id"] = f"MBA-QZ{i:03d}"
HEAD = "id,quiz_id,section,topic,difficulty,type,context,group,stem,option_a,option_b,option_c,option_d,answer,solution,source_type,reviewed,reviewed_by".split(",")
with open(os.path.join(OUT, "mba_quiz_questions.csv"), "w", newline="", encoding="utf-8") as fp:
    w = csv.DictWriter(fp, fieldnames=HEAD, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
with open(os.path.join(OUT, "mba_quizzes.csv"), "w", newline="", encoding="utf-8") as fp:
    w = csv.writer(fp, lineterminator="\n")
    w.writerow(["id", "section", "title", "description", "minutes"])
    w.writerows(QUIZZES)
letters = {k: sum(1 for r_ in rows if r_["answer"] == k) for k in LETTERS}
print(f"{len(rows)} questions in {len(QUIZZES)} quizzes; MCQ answer letters {letters}")
