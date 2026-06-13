"""Career OS scoring: profile-to-job match, 0-100.
Expanded vocabulary for Mechatronics/Embedded/Aerospace students.
Falls back to a sensible Mechatronics baseline when no CV is uploaded.
"""
from __future__ import annotations

SKILL_ALIASES: dict[str, list[str]] = {
    # Programming
    "python":        ["python"],
    "c++":           ["c++", "cpp", "c/c++"],
    "c":             [" c ", "embedded c", "ansi c"],
    "java":          ["java"],
    "javascript":    ["javascript", "typescript", "js/ts"],
    "rust":          ["rust"],
    "vhdl":          ["vhdl", "verilog", "fpga"],
    # Embedded / HW
    "embedded":      ["embedded", "firmware", "microcontroller", "mcu", "stm32", "esp32",
                      "arm cortex", "rtos", "freertos", "bare metal", "low-level"],
    "electronics":   ["electronics", "elektronik", "pcb", "altium", "kicad", "circuit",
                      "schematic", "ltspice", "eagle", "hardware design", "hardwareentwicklung"],
    "can bus":       ["can bus", "canbus", "can-bus", "autosar", "lin bus", "flexray", "eth/ip"],
    # Robotics / Automation
    "robotics":      ["robotics", "robotik", " ros", "ros2", "robot operating system",
                      "moveit", "gazebo", "ros-control"],
    "automation":    ["automation", "automatisierung", "scada", "hmi", "industrie 4.0",
                      "industry 4.0", "iot", "iiot"],
    "plc":           ["plc", "sps", "tia portal", "step 7", "iec 61131", "codesys",
                      "simatic", "beckhoff", "b&r"],
    "control":       ["control system", "control theory", "regelungstechnik", "pid", "lqr",
                      "closed loop", "open loop", "regelkreis", "motion control"],
    # Simulation / Analysis
    "matlab":        ["matlab", "simulink", "stateflow", "polyspace"],
    "ansys":         ["ansys", "abaqus", "comsol", "nastran", "fem", "fea", "cfd"],
    "cad":           ["cad", "solidworks", "catia", "nx", "creo", "autocad",
                      "fusion 360", "inventor", "siemens nx"],
    # AI / ML
    "machine learning": ["machine learning", "deep learning", "tensorflow", "pytorch",
                         "keras", "neural network", "ai/ml", "künstliche intelligenz"],
    "computer vision":  ["computer vision", "opencv", "object detection", "image processing",
                          "yolo", "bildverarbeitung"],
    # Aerospace / UAV
    "uav":           ["uav", "drone", "drohne", "mavlink", "px4", "ardupilot",
                      "avionics", "avionic", "unmanned"],
    "aerospace":     ["aerospace", "luft", "raumfahrt", "aircraft", "satellite",
                      "propulsion", "aero", "space systems"],
    # Tools / Ops
    "linux":         ["linux", "ubuntu", "yocto", "buildroot", "bash"],
    "git":           ["git", "github", "gitlab", "version control", "ci/cd"],
    "docker":        ["docker", "container", "kubernetes"],
    "testing":       ["unit test", "pytest", "gtest", "hardware in the loop", "hil", "sil", "mil"],
    # Languages
    "german":        ["german", "deutsch", "deutschkenntnisse"],
    "english":       ["english", "englisch"],
}

# Jobs with these words are NEVER relevant for a student unless also Werkstudent/Praktikum
EXCLUDE_IF_NOT_STUDENT = [
    "ausbildung", "kfz-mechatroniker", "kfz mechatroniker",
    "lagerlogistik", "kaufmann", "kauffrau", "verkäufer",
    "fahrer", "elektriker", "anlagenmechaniker",
]

ROLE_TERMS   = ["praktikum", "werkstudent", "internship", "working student",
                "thesis", "abschlussarbeit", "bachelor", "master", "student"]
FIELD_TERMS  = ["mechatronic", "mechatronik", "robot", "embedded", "automation",
                "automatisierung", "control", "elektro", "avionic", "uav",
                "engineering", "ingenieur", "aerospace", "raumfahrt"]

# Default skills assumed for a Mechatronics student with no CV on file
MECHATRONICS_DEFAULT: set[str] = {
    "embedded", "c++", "electronics", "automation", "control", "matlab", "python", "german"
}


def normalize_skills(items) -> set[str]:
    blob = " ".join(str(i) for i in (items or [])).lower()
    return {canon for canon, aliases in SKILL_ALIASES.items() if any(a in blob for a in aliases)}


def extract_job_skills(text: str) -> set[str]:
    t = (text or "").lower()
    return {canon for canon, aliases in SKILL_ALIASES.items() if any(a in t for a in aliases)}


def is_student_role(title: str) -> bool:
    t = title.lower()
    return any(w in t for w in ROLE_TERMS)


def is_irrelevant(title: str) -> bool:
    t = title.lower()
    if not is_student_role(t):
        return any(kw in t for kw in EXCLUDE_IF_NOT_STUDENT)
    return False


def score_job(profile_skills: set[str], title: str, description: str = "") -> dict:
    # Use default Mechatronics profile when no CV is uploaded
    skills = profile_skills if profile_skills else MECHATRONICS_DEFAULT

    text = f"{title}\n{description}".lower()
    job_skills = extract_job_skills(text)
    matched   = skills & job_skills
    missing   = job_skills - skills

    overlap  = len(matched) / len(job_skills) if job_skills else 0.0
    coverage = len(matched) / len(skills) if skills else 0.0
    role_b   = 0.15 if any(t in text for t in ROLE_TERMS) else 0.0
    field_b  = 0.10 if any(t in text for t in FIELD_TERMS) else 0.0

    raw   = 0.50 * overlap + 0.25 * coverage + role_b + field_b
    score = round(100 * min(1.0, raw))

    return {"score": score, "matched": sorted(matched),
            "missing": sorted(missing), "job_skills": sorted(job_skills)}
