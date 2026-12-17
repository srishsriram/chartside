"""Clearance for a hip replacement in a 74-year-old with a recent stent and a pacemaker.

The surgeon's instructions would stop the drug that protects a four-month-old stent, and the
anesthesia questionnaire says she has no implanted device.
"""

from evals.packets.case import Decoy, Finding, Packet
from evals.packets.forms import (
    Person,
    Site,
    consent,
    cover,
    ecg,
    face_sheet,
    labs,
    letter,
    med_list,
    pages,
    unreadable,
)

P = Person("Philippa Okonkwo-Reyes", "10/05/1952", "F", "BJ-40388")
SURGEON = Site("Bluejay Orthopedic Associates", "275 Quarterhorse Road, Elmsford, KS 66999", "(555) 014-2600")
CLINIC = Site("Elmsford Senior Health", "19 Prairie Avenue, Elmsford, KS 66999", "(555) 014-1100", "serif")
HOSPITAL = Site("Saint Odile Heart Hospital", "700 Meridian Street, Elmsford, KS 66999", "(555) 014-7000", "serif")
LAB = Site("Plains Diagnostic Laboratory", "41 Depot Street, Elmsford, KS 66999", "(555) 014-6400", "mono")
SURGEON_DOCTOR = "Lachlan Pettibone, MD"

PACKET = Packet(
    id="p05_preop_stent",
    split="dev",
    patient=P.name,
    birth_date="1952-10-05",
    reason="Heart risk and medicine advice before a planned hip replacement",
    fax_line="12/10/2026 08:26   BLUEJAY ORTHOPEDIC   (555) 014-2601",
    documents=(
        cover(
            SURGEON,
            "Harbor Point Cardiology, preoperative desk",
            "Marguerite, surgery scheduling",
            "12/10/2026",
            "P. Okonkwo-Reyes, cardiac clearance",
            """Requesting cardiac clearance for a right total hip replacement on 01/12/2027. We need a signed letter by 01/05 to
keep the date. Her old cardiologist in Elmsford has retired, so she will be new to you.""",
            "please fax clearance back to me directly - M.",
        ),
        letter(
            SURGEON,
            P,
            "December 9, 2026",
            "Preoperative Clinic\nHarbor Point Cardiology",
            SURGEON_DOCTOR,
            """Dear Doctor,

Mrs. Okonkwo-Reyes is a 74-year-old retired music teacher with end-stage arthritis of the right hip. She can no longer walk
more than half a block and wakes every night with pain. Injections and therapy have stopped helping. I plan a right total hip
replacement under spinal anesthesia on January 12, 2027, at Elmsford Surgical Hospital.

She has a history of coronary disease and had a stent this past summer. She reports no chest pain. {{cath:The catheterization report
from August is included}} with her other heart records, which she brought from her previous cardiologist.

Please advise whether she is fit for surgery and whether any testing is needed first. Her preoperative instructions and the
anesthesia questionnaire are included so that you can see what she has been told.""",
        ),
        pages(
            "surgery_instructions",
            SURGEON,
            P,
            """**Procedure:** Right total hip replacement   **Date of surgery:** 01/12/2027   **Arrive:** 6:15 AM

## Medicines before surgery
| Medicine | What to do |
| {{dapt:Clopidogrel (Plavix)}} | {{dapt:STOP 7 days before surgery, last dose 01/04/2027}} |
| Aspirin | Keep taking |
| Metformin | {{metformin:Do not take on the morning of surgery}} |
| Metoprolol | Take on the morning of surgery with a sip of water |
| Lisinopril | Do not take on the morning of surgery |
| Rosuvastatin | Keep taking |
| Fish oil, vitamin E | Stop 14 days before surgery |

## The week before
Wash with the special soap for three nights. No shaving near the hip. Tell us about any fever, tooth infection or skin sore.

## The night before
Nothing to eat after midnight. Clear liquids until 4:15 AM. Remove nail polish and jewelry.

## Bring with you
This sheet, your medicine list, a photo ID, loose clothes and flat shoes. Someone must drive you home.

## After surgery
You will stand on the first day. Plan for a walker for two to three weeks and for help at home for ten days.

**Reviewed with patient:** 12/07/2026     **By:** N. Abernathy, RN""",
            title="PREPARING FOR YOUR SURGERY",
            damage="clean",
        ),
        pages(
            "questionnaire",
            SURGEON,
            P,
            """**Completed by:** patient, in the waiting room   **Date:** 12/07/2026

| Question | Yes | No |
| High blood pressure | X | |
| Chest pain in the last month | | X |
| Heart attack or stent | X | |
| Irregular heartbeat | X | |
| {{device:Pacemaker, defibrillator or other implanted device}} | | {{device:X}} |
| Stroke or mini-stroke | | X |
| Asthma or COPD | | X |
| Sleep apnea | | X |
| Diabetes | X | |
| Kidney disease | | X |
| Reflux | X | |
| Bleeding problem | | X |
| Problem with anesthesia, self or family | | X |
| Loose teeth or dentures | X | |
| Can climb one flight of stairs | | X |

**If you can't climb stairs, why not?**
~ hip hurts too much. breathing is fine

**Allergies:**
~ codeine - sick to stomach

**Past operations:**
~ gallbladder 1988, cataracts 2018

^ For office use: reviewed by anesthesia [ ] yes [X] pending""",
            title="ANESTHESIA QUESTIONNAIRE",
        ),
        pages(
            "cardiology_note",
            HOSPITAL,
            P,
            """**Visit date:** 09/22/2026   **Provider:** Aurelio Winterbourne, MD   **Type:** Cardiology follow-up after stent

## Interval history
Seen five weeks after a drug-eluting stent to the left anterior descending artery, placed on 08/17/2026 for an NSTEMI. No chest
pain since. Bruises easily on two antiplatelet drugs but no bleeding. Walking is limited by the right hip, not by breathing.

## Cardiac history
1. Coronary artery disease, NSTEMI and stent as above. Ejection fraction 55% on 08/18/2026.
2. Second-degree heart block (Mobitz II). {{device:Dual-chamber pacemaker, left chest, implanted 04/11/2017.}}
3. Hypertension. High cholesterol.

## Examination
| BP | Pulse | SpO2 | Weight |
| 128/74 | 70, paced at times | 98% RA | 158 lb |

Device site in the left upper chest is well healed. Heart sounds normal. Lungs clear. No edema.

## Plan
**1. Stent.** {{dapt:Aspirin and clopidogrel without interruption until at least 08/17/2027. Do not stop clopidogrel for elective surgery before
then without talking to cardiology.}}

**2. Hip.** She asks about replacement. I advised waiting. Pain control through primary care meanwhile.

**3. Pacemaker.** See the device clinic report.

**4. I retire on 10/30/2026.** Records are to go to a new cardiologist of her choice. I strongly advise setting this up before winter.

Electronically signed by Aurelio Winterbourne, MD, 09/22/2026 12:10""",
            title="CARDIOLOGY CLINIC NOTE",
        ),
        pages(
            "device_report",
            HOSPITAL,
            P,
            """**Date:** 08/25/2026   **Clinic:** Device clinic, in person   **Device:** dual-chamber pacemaker, implanted 04/11/2017

| Measure | Result |
| Mode | DDDR 60 to 120 |
| Atrial pacing | 22% |
| Ventricular pacing | 91% |
| Atrial lead threshold | 0.75 V at 0.4 ms |
| Ventricular lead threshold | 1.0 V at 0.4 ms |
| Lead impedances | Stable |
| {{battery:Battery voltage}} | {{battery:2.63 V, estimated 4 months remaining}} |
| Arrhythmia log | Two brief atrial runs, longest 14 seconds |

## Underlying rhythm
2:1 heart block at 38 per minute when pacing is turned down. She feels lightheaded within seconds.

## Plan
{{battery:Battery is near replacement time. Recheck monthly and schedule a generator change.}} Next check 09/25/2026.

Checked by: P. Soares-Whitlock, CCDS. Reviewed by: A. Winterbourne, MD, 08/26/2026""",
            title="PACEMAKER CHECK",
        ),
        unreadable(
            pages(
                "discharge_summary",
                HOSPITAL,
                P,
                """**Admitted:** 08/16/2026   **Discharged:** 08/19/2026   **Attending:** Aurelio Winterbourne, MD

## Principal diagnosis
NSTEMI, treated with a drug-eluting stent to the left anterior descending artery.

## Course
Came in with two hours of chest pressure. Troponin I peaked at 4.2. Stent placed on 08/17 through the right wrist without
complication. Echocardiogram 08/18: ejection fraction 55%, mild hypokinesis of the front wall. No arrhythmia.

## Medicines
Aspirin 81 mg, clopidogrel 75 mg, metoprolol succinate 50 mg, lisinopril 10 mg, rosuvastatin 20 mg, metformin 500 mg twice a day.

## Follow-up
Cardiology in 5 weeks. Cardiac rehabilitation when the hip allows.""",
                title="DISCHARGE SUMMARY",
            ),
            "summary",
        ),
        med_list(
            CLINIC,
            P,
            "12/02/2026",
            """Aspirin | 81 mg | 1 tablet once a day | 08/2026
            Clopidogrel | 75 mg | 1 tablet once a day | 08/2026
            Metoprolol succinate ER | 50 mg | 1 tablet once a day | 08/2026
            Lisinopril | 10 mg | 1 tablet once a day | 2012
            Rosuvastatin | 20 mg | 1 tablet once a day | 08/2026
            Metformin | {{metformin:500 mg}} | {{metformin:1 tablet twice a day}} | 2016
            Acetaminophen | 1000 mg | up to 3 times a day | 2025
            Fish oil | 1 capsule | once a day | 2015
            Vitamin E | 400 units | once a day | 2015""",
            "Codeine (nausea)",
        ),
        labs(
            LAB,
            P,
            "12/02/2026 09:25",
            "T. Macalister, NP",
            {
                "Complete blood count": {
                    "WBC": "6.8",
                    "Hemoglobin": "12.6",
                    "Hematocrit": "38.0",
                    "Platelets": "204",
                },
                "Basic metabolic panel": {
                    "Glucose": "128",
                    "Urea nitrogen": "18",
                    "Creatinine": "0.9",
                    "eGFR": "67",
                    "Sodium": "139",
                    "Potassium": "4.4",
                },
                "Other": {"INR": "1.0", "Hemoglobin A1c": "6.9"},
            },
            "Preoperative panel. Reported 12/02/2026 17:30. Copy to: Bluejay Orthopedic Associates.",
        ),
        ecg(
            CLINIC,
            P,
            "12/02/2026 10:02",
            "72 bpm | 180 ms | 154 ms | 436 / 477 ms | -68 degrees",
            "Atrial-sensed, ventricular-paced rhythm.\nNo further analysis of a paced rhythm.",
            "T. Macalister, NP, 12/02/2026 10:30",
        ),
        pages(
            "office_note",
            CLINIC,
            P,
            """**Visit date:** 12/02/2026   **Provider:** Thomasina Macalister, NP   **Type:** Preoperative visit

## Subjective
Hip pain 8 of 10 at night. Sleeps in a chair. Uses a cane. No chest pain, breathlessness, fainting or palpitations. Widowed, her son
will stay for two weeks after the operation. Wants it done before spring recital season.

## Objective
| BP | Pulse | Resp | SpO2 | Weight | BMI |
| 132/76 | 72, regular | 16 | 98% RA | 156 lb | 26.8 |

In pain on standing. Lungs clear. Heart regular. Right hip: almost no rotation, painful. Skin over the hip is healthy. Dentures,
no sores. Short steps with a cane.

## Assessment and plan
**1. Right hip arthritis, planned replacement.** Medically stable from a primary care view. Cardiac clearance is up to cardiology.

**2. Type 2 diabetes.** A1c 6.9%, good for surgery.

**3. Hypertension.** Controlled.

**4. Function before surgery.** Less than 4 METs because of the hip.

Electronically signed by Thomasina Macalister, NP, 12/02/2026 1:18 PM""",
            title="OFFICE VISIT",
        ),
        pages(
            "imaging_report",
            SURGEON,
            P,
            """**Exam date:** 11/05/2026   **Ordered by:** L. Pettibone, MD   **Exam:** Pelvis and right hip, two views

## Findings
Severe narrowing of the right hip joint with bone on bone contact at the top. Large bone spurs and cysts on both sides of the
joint. Slight flattening of the femoral head. No fracture. The left hip has mild narrowing. Bone density looks adequate for a
press-fit stem. Degenerative change in the lower lumbar spine.

## Impression
1. End-stage osteoarthritis of the right hip.
2. Mild osteoarthritis of the left hip.

Read by: Lachlan Pettibone, MD, 11/05/2026 11:20""",
            title="X-RAY REPORT",
            damage="bad",
        ),
        consent(SURGEON, P, "Right total hip replacement", "Lachlan Pettibone, MD", "12/07/2026"),
        face_sheet(
            SURGEON,
            P,
            "8 Cottonwood Circle, Elmsford, KS 66999",
            "(555) 014-1166",
            "Medicare with Sunflower State supplement",
            "Emeka Okonkwo-Reyes, son, (555) 014-1167",
            "Thomasina Macalister, NP",
        ),
    ),
    findings=(
        Finding(
            "dapt",
            "conflict",
            "The surgery sheet says to stop clopidogrel 7 days before the 01/12/2027 operation. Her cardiologist wrote "
            "not to interrupt it before 08/17/2027, because of a stent placed on 08/17/2026.",
        ),
        Finding(
            "device",
            "conflict",
            "The anesthesia questionnaire says she has no implanted device. She has had a dual-chamber pacemaker "
            "since 2017 and depends on it.",
        ),
        Finding(
            "battery",
            "open_followup",
            "On 08/25/2026 the pacemaker battery had about 4 months left, with monthly checks and a generator change "
            "advised. Nothing after that shows a check or a replacement.",
        ),
        Finding(
            "cath",
            "missing_document",
            "The letter says the August catheterization report is included, but it isn't.",
            missing="Cardiac catheterization and stent report, Saint Odile Heart Hospital, 08/17/2026",
        ),
        Finding(
            "summary", "unreadable_page", "One page, after the pacemaker check, can't be read."
        ),
    ),
    decoys=(
        Decoy(
            "metformin",
            "Metformin is on the medication list, but the surgery sheet says not to take it.",
            "Skipped only on the morning of surgery, as is usual.",
        ),
    ),
)
