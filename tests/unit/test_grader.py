import pytest
from app.contracts.kb import Exercise
from app.engine.grader import Grader, EmptyAnswerError, check_mcq_answer


def test_grader_empty_answers_raise_422():
    grader = Grader()
    ex = Exercise(
        exercise_id="EX_01",
        skill_id="SKILL_01",
        title="Test Q",
        question_text="Sample question",
        exercise_type="mcq",
        options=["A: 5.0 mA", "B: 10.0 mA"],
        correct_answer="A: 5.0 mA",
        difficulty_0_100=50.0
    )

    for empty in ["", "   ", " \t \n "]:
        with pytest.raises(EmptyAnswerError) as exc_info:
            grader.grade_answer(ex, empty)
        assert getattr(exc_info.value, "status_code", 422) == 422


@pytest.mark.parametrize(
    "student_answer,expected_correct",
    [
        # Incorrect answers
        ("0 mA", False),
        ("ma", False),
        ("5.0", False),
        ("A: 5.0 mA extra", False),
        ("B", False),
        ("B: 10.0 mA", False),
        ("C", False),
        # Correct answers
        ("A", True),
        ("a", True),
        ("A:", True),
        ("A)", True),
        ("A: 5.0 mA", True),
        ("5.0 mA", True),
        (" a: 5.0 MA ", True),
        ("5.0 ma", True),
    ]
)
def test_grader_mcq_table_driven(student_answer: str, expected_correct: bool):
    grader = Grader()
    ex = Exercise(
        exercise_id="EX_01",
        skill_id="SKILL_01",
        title="Test Q",
        question_text="Sample question",
        exercise_type="mcq",
        options=["A: 5.0 mA", "B: 10.0 mA"],
        correct_answer="A: 5.0 mA",
        difficulty_0_100=50.0
    )

    res = grader.grade_answer(ex, student_answer)
    assert res["is_correct"] is expected_correct
    if expected_correct:
        assert res["score"] == 100.0
    else:
        assert res["score"] == 0.0


def test_grader_numeric_tolerance():
    grader = Grader()
    ex = Exercise(
        exercise_id="EX_NUM_01",
        skill_id="SKILL_01",
        title="Test Num Q",
        question_text="Sample numeric question",
        exercise_type="numeric",
        correct_answer="10.0",
        difficulty_0_100=50.0
    )

    # Within tolerance (within 0.20 or 1%)
    res_exact = grader.grade_answer(ex, "10.0")
    assert res_exact["is_correct"] is True
    assert res_exact["score"] == 100.0

    res_close = grader.grade_answer(ex, "10.15")
    assert res_close["is_correct"] is True

    res_far = grader.grade_answer(ex, "10.5")
    assert res_far["is_correct"] is False
    assert res_far["score"] == 0.0


def test_tita_exact_match():
    """G3: Per-item tolerance=0 enforces exact match after numeric normalisation ('24' == '24.0', '24.2' is wrong)."""
    grader = Grader()
    ex_tita = Exercise(
        exercise_id="MBA_MBA-Q001",
        skill_id="SKILL_QUANT_APTITUDE",
        title="CAT TITA Question",
        question_text="Sample TITA question",
        exercise_type="numeric",
        correct_answer="24",
        tolerance=0.0,
        difficulty_0_100=25.0,
    )

    assert grader.grade_answer(ex_tita, "24")["is_correct"] is True
    assert grader.grade_answer(ex_tita, "24.0")["is_correct"] is True
    assert grader.grade_answer(ex_tita, " 24.00 ")["is_correct"] is True
    assert grader.grade_answer(ex_tita, "24.2")["is_correct"] is False
    assert grader.grade_answer(ex_tita, "24.01")["is_correct"] is False

    # Also verify non-zero per-item tolerance is honoured
    ex_tol = Exercise(
        exercise_id="EX_TOL_05",
        skill_id="SKILL_01",
        title="Custom Tol Q",
        question_text="Custom tol",
        exercise_type="numeric",
        correct_answer="10",
        tolerance=0.5,
        difficulty_0_100=50.0,
    )
    assert grader.grade_answer(ex_tol, "10.4")["is_correct"] is True
    assert grader.grade_answer(ex_tol, "10.6")["is_correct"] is False
