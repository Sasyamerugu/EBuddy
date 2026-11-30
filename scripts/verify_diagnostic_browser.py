"""
Automated Playwright verification script for Diagnostic Live UI.
Captures screenshots for all required verification milestones.

Prerequisites (development environment only):
    pip install -r requirements-dev.txt

Usage:
    python scripts/verify_diagnostic_browser.py
"""
import os
import time
from playwright.sync_api import sync_playwright

SCREENSHOT_DIRS = [
    r"docs\evidence\diagnostic",
    r"C:\Users\SUSHEEL SAGAR\.gemini\antigravity\brain\8a3159a0-6f9f-46f9-b7aa-060120871c03\screenshots"
]

def save_screenshots(page, filename):
    for d in SCREENSHOT_DIRS:
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, filename)
        page.screenshot(path=path, full_page=True)
        print(f"[Saved Screenshot] {path}")

def run_verification():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()

        print("\n--- 1. Reset storage & load diagnostic page for EE student ---")
        page.goto("http://localhost:8000/diagnostic")
        page.evaluate("() => { localStorage.setItem('ebuddy_active_student_id', 'CONF_STU_EE_POWER_01'); sessionStorage.clear(); }")
        page.reload()
        page.wait_for_selector("#diagnostic-container .card")

        # Check Question 1
        print("\n--- 2. Verifying Question 1 elements ---")
        badge_text = page.locator(".badge:has-text('Draft – not yet reviewed')").inner_text()
        progress_text = page.locator("text=/Question 1 of [0-9]+/").inner_text()
        print(f"Badge: {badge_text}")
        print(f"Progress: {progress_text}")
        assert "draft – not yet reviewed" in badge_text.lower()
        assert "Question 1 of 8" in progress_text

        submit_btn = page.locator("#btn-submit-answer")
        assert submit_btn.is_disabled(), "Submit button must be disabled before selection"
        print("[OK] Submit button is disabled before selecting an option")

        save_screenshots(page, "01_question_1_draft_badge.png")

        # Select option A
        print("\n--- 3. Select radio option and submit Q1 ---")
        first_radio = page.locator('input[name="diag_opt"]').first
        first_radio.check()
        assert not submit_btn.is_disabled(), "Submit button must be enabled after selection"
        print("[OK] Submit button is enabled after selecting radio")
        submit_btn.click()

        # Wait for feedback & Question 2
        print("\n--- 4. Wait for Question 2 & submit Q2 ---")
        page.wait_for_selector("text=/Question 2 of [0-9]+/")
        print("Question 2 loaded:", page.locator("text=/Question 2 of [0-9]+/").inner_text())
        page.locator('input[name="diag_opt"]').first.check()
        page.locator("#btn-submit-answer").click()

        # Wait for Question 3
        print("\n--- 5. Wait for Question 3 & verify page reload / resume ---")
        page.wait_for_selector("text=/Question 3 of [0-9]+/")
        q3_text_before = page.locator("h3").inner_text()
        print(f"Question 3 before refresh: {q3_text_before[:60]}...")

        print("Refreshing browser page...")
        page.reload()
        page.wait_for_selector("text=/Question 3 of [0-9]+/")
        q3_text_after = page.locator("h3").inner_text()
        print(f"Question 3 after refresh: {q3_text_after[:60]}...")
        assert q3_text_before == q3_text_after, "Resumed question text should match"
        print("[OK] Clean resume on Question 3 verified!")

        save_screenshots(page, "02_resumed_question_3.png")

        # Answer remaining questions until completion screen
        print("\n--- 6. Answering remaining questions until completion ---")
        while True:
            # Check if completion screen appeared
            if page.locator("text=ASSESSMENT COMPLETE").count() > 0:
                print("Assessment complete screen detected!")
                break
            
            # If a question card is present, answer it
            if page.locator('input[name="diag_opt"]').count() > 0:
                q_num = page.locator("text=/Question [0-9]+ of [0-9]+/").inner_text()
                print(f"Answering {q_num}...")
                page.locator('input[name="diag_opt"]').first.check()
                page.locator("#btn-submit-answer").click()
                time.sleep(1.2)
            else:
                time.sleep(0.5)

        # Completion screen checks
        print("\n--- 7. Verifying completion screen ---")
        page.wait_for_selector("text=ASSESSMENT COMPLETE")
        save_screenshots(page, "03_completion_screen.png")

        # Click Review Answers
        print("\n--- 8. Clicking Review Answers button ---")
        review_btn = page.locator("#btn-review-answers")
        review_btn.click()
        page.wait_for_selector("#diag-review-container h3")
        time.sleep(0.5)
        print("[OK] Detailed Assessment Review rendered!")
        save_screenshots(page, "04_review_screen.png")

        # Switch to UPSC Student
        print("\n--- 9. Switching to UPSC Student (CONF_STU_UPSC_01) ---")
        page.evaluate("() => { localStorage.setItem('ebuddy_active_student_id', 'CONF_STU_UPSC_01'); localStorage.setItem('ebuddy_active_goal_id', 'GOAL_UPSC_CSE'); sessionStorage.clear(); }")
        page.reload()
        page.wait_for_selector(".alert-warning")
        notice_text = page.locator(".alert-warning").inner_text()
        print(f"UPSC Notice: {notice_text}")
        assert "No practice questions are available yet for" in notice_text
        print("[OK] UPSC 'no practice questions available' notice verified!")
        save_screenshots(page, "05_upsc_no_questions.png")

        browser.close()
        print("\n✅ ALL LIVE UI VERIFICATIONS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    run_verification()
