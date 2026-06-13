"""Tests for the deterministic Career OS scoring. No network, LLM, or DB."""
from careeros.scoring import normalize_skills, extract_job_skills, score_job


def test_normalize_maps_freetext_to_canonical():
    s = normalize_skills(["Python", "Embedded C++", "ROS for robotics", "MATLAB/Simulink"])
    assert {"python", "c++", "embedded", "robotics", "matlab"} <= s


def test_extract_job_skills_from_text():
    js = extract_job_skills("Internship: Embedded firmware in C++ on STM32, ROS2 a plus")
    assert {"embedded", "c++", "robotics"} <= js


def test_strong_match_scores_high():
    profile = normalize_skills(["Python", "C++", "Embedded systems", "ROS", "Linux", "Git"])
    r = score_job(profile, "Praktikum Embedded Software (C++)",
                  "Embedded firmware, microcontroller, ROS2, Linux, Git, mechatronics team")
    assert r["score"] >= 80
    assert "embedded" in r["matched"] and "c++" in r["matched"]


def test_weak_match_scores_low():
    profile = normalize_skills(["Python", "Embedded", "C++"])
    r = score_job(profile, "Marketing Working Student", "social media, content, copywriting")
    assert r["score"] <= 30


def test_skill_gap_lists_missing():
    profile = normalize_skills(["Python"])
    r = score_job(profile, "Robotics Internship", "Python, ROS, CAN bus, PLC automation")
    assert "python" in r["matched"]
    assert "robotics" in r["missing"] or "plc" in r["missing"]


def test_empty_profile_still_scores_by_role_and_field():
    r = score_job(set(), "Werkstudent Mechatronik", "Robotik und Automatisierung")
    assert r["score"] > 0
