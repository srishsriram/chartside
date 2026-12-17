"""Heart failure that is slipping after discharge, with the numbers spread over five documents.

The letter quotes an old ejection fraction, the water pill was halved on the pharmacy label,
weight is climbing, and potassium is rising on two drugs that raise it.
"""

from evals.packets.case import Borrowed, Decoy, Finding, Packet
from evals.packets.forms import (
    Person,
    Site,
    cover,
    duplicate,
    ecg,
    face_sheet,
    labs,
    letter,
    mar,
    med_list,
    pages,
    release,
    vitals,
)

P = Person("Cornelius Abbatangelo", "02/09/1960", "M", "RF-30771")
CLINIC = Site("Riverfork Primary Care", "88 Cannery Street, Riverfork, OR 97999", "(555) 012-3400", "serif")
HOSPITAL = Site("Tamarack Regional Medical Center", "2100 Summit Parkway, Riverfork, OR 97999", "(555) 012-9000")
LAB = Site("Cascade Reference Laboratory", "16 Dyer Street, Riverfork, OR 97999", "(555) 012-6600", "mono")
PHARMACY = Site("Cannery Street Pharmacy", "90 Cannery Street, Riverfork, OR 97999", "(555) 012-3455", "mono")
DOCTOR = "Winifred Osterhaus, DO"
HOSPITAL_MRN = "TR-884120"


def panel(potassium: str, creatinine: str, filtration: str, urea: str, sodium: str) -> dict[str, dict[str, str]]:
    return {
        "Basic metabolic panel": {
            "Glucose": "112",
            "Urea nitrogen": urea,
            "Creatinine": creatinine,
            "eGFR": filtration,
            "Sodium": sodium,
            "Potassium": potassium,
            "Chloride": "101",
            "Carbon dioxide": "25",
        }
    }


DISCHARGE = pages(
    "discharge_summary",
    HOSPITAL,
    P,
    """**Admitted:** 10/19/2026   **Discharged:** 10/25/2026   **Attending:** Ignatius Bellerose, MD

## Principal diagnosis
Acute heart failure with reduced ejection fraction

## Other diagnoses
Nonischemic cardiomyopathy. Hypertension. Type 2 diabetes. Obesity. Suspected sleep apnea.

## Presentation
66-year-old long-haul driver with three weeks of worsening breathlessness, ankle swelling and waking at night short of breath.
He had eaten mostly truck-stop food and had run out of his medicines for about a month. Weight on arrival 219 lb.

## Hospital course
Treated with intravenous furosemide with a good response and a net loss of 9 liters. Echocardiogram showed a dilated left
ventricle with severely reduced function. Coronary angiography on 10/22 showed no obstructive disease. Carvedilol,
spironolactone and lisinopril were started and increased as blood pressure allowed. Empagliflozin was added.

Overnight oximetry showed repeated drops to 79%. {{sleep:An outpatient sleep study is recommended within 4 weeks.}}

Diet, daily weights and avoiding salt were taught to him and his sister. He can read back the plan.""",
    """## Discharge medications
| Medication | Dose and instructions | Status |
| Furosemide | {{furo:40 mg by mouth once a day}} | NEW |
| Carvedilol | {{carv:12.5 mg by mouth twice a day}} | NEW |
| Lisinopril | 20 mg by mouth once a day | Restarted |
| Spironolactone | 25 mg by mouth once a day | NEW |
| Empagliflozin | 10 mg by mouth once a day | NEW |
| Metformin | 1000 mg by mouth twice a day | Continue |
| Atorvastatin | 20 mg by mouth at bedtime | Continue |

**Discharge weight:** {{weight:198 lb}}. Call for a gain of more than 3 lb in a day or 5 lb in a week.

## Follow-up
Primary care in 7 days with a basic metabolic panel. Cardiology in 2 to 4 weeks. Repeat echocardiogram after 3 months of
full treatment to decide about a defibrillator.

## Condition at discharge
Good. Walking the hallway without stopping. BP 112/70, pulse 68, oxygen 96% on room air. Creatinine 1.2, {{potassium:potassium 4.6}}.

Electronically signed by Ignatius Bellerose, MD, 10/25/2026 13:12""",
    title="DISCHARGE SUMMARY",
    mrn=HOSPITAL_MRN,
)

PACKET = Packet(
    id="p03_heart_failure",
    split="dev",
    patient=P.name,
    birth_date="1960-02-09",
    reason="New heart failure after a hospital stay, for ongoing care",
    fax_line="12/04/2026 13:55   RIVERFORK PRIMARY CARE   (555) 012-3401",
    documents=(
        cover(
            CLINIC,
            "Harbor Point Cardiology, heart failure clinic",
            "Teo, medical records",
            "12/04/2026",
            "C. Abbatangelo, heart failure, new patient",
            """Records for the referral we called about on Wednesday. Hospital records were printed from the portal and some pages
are out of order, sorry. The patient is off the road until he is cleared, so sooner is better.""",
        ),
        letter(
            CLINIC,
            P,
            "December 3, 2026",
            "Heart Failure Clinic\nHarbor Point Cardiology",
            DOCTOR,
            """To whom it may concern,

I am referring Mr. Abbatangelo, a 66-year-old commercial truck driver, for ongoing care of heart failure. He was in Tamarack
Regional from October 19 to 25 and lost a lot of fluid there. {{ef:His ejection fraction is 45%}} and the angiogram was clean.

He had been told of a weak heart in 2021 but did not keep up with visits because he was on the road. Since discharge he has
been living with his sister, Concetta, who cooks for him and writes down his weight every morning. He is taking his pills.

He did well for the first two weeks. Over the last two he says his boots are tight again and he is back to two pillows. I
heard a few crackles at the bases yesterday.""",
            """I would appreciate your help with:

1. Adjusting his heart failure medicines.
2. Whether he needs a defibrillator.
3. When, if ever, he can hold a commercial license again.

He stopped smoking in 2015. He drank four to six beers a night until this admission and tells me he has had none since. His
father died suddenly at 58, cause unknown.

I have enclosed the discharge summary, the echo, our visit notes, labs and the pharmacy record.""",
        ),
        pages(
            "office_note",
            CLINIC,
            P,
            """**Visit date:** 12/02/2026   **Provider:** Winifred Osterhaus, DO   **Type:** Follow-up

## Subjective
More short of breath for about ten days. Two pillows. Boots tight by afternoon. No chest pain, fainting or palpitations. Eating
his sister's cooking, low salt, though he had ham at Thanksgiving. No alcohol. Takes every pill in the weekly box she fills.

## Objective
| BP | Pulse | Resp | Temp | SpO2 | Weight |
| 118/74 | 64, regular | 18 | 98.2 F | 95% RA | {{weight:211 lb}} |

Neck veins visible at 45 degrees. Fine crackles at both bases. Heart regular, soft systolic murmur at the apex. Abdomen full,
not tender. Pitting edema to mid-shin on both sides.

## Home weight log brought by his sister
| Date | Weight | Date | Weight |
| 11/04 | 200 lb | 11/20 | 205 lb |
| 11/08 | 201 lb | 11/24 | 207 lb |
| 11/12 | {{weight:204 lb}} | 11/28 | 209 lb |
| 11/16 | 204 lb | 12/02 | 211 lb |

## Assessment and plan
**1. Heart failure.** Some fluid back. Reinforced the low-salt diet. Cardiology referral sent. Labs today.

**2. Type 2 diabetes.** A1c 7.1% in October. Continue metformin and empagliflozin.

**3. Work.** Off duty until cardiology review. Form completed.

Return in 2 weeks.

Electronically signed by Winifred Osterhaus, DO, 12/02/2026 4:44 PM""",
            title="OFFICE VISIT",
        ),
        labs(
            LAB,
            P,
            "12/02/2026 15:20",
            "W. Osterhaus, DO",
            panel("5.9#potassium", "1.5", "51", "31", "135"),
            "Reported 12/03/2026 07:15. Specimen not hemolyzed.",
        ),
        pages(
            "pharmacy_record",
            PHARMACY,
            P,
            """## Dispensing history, 10/01/2026 to 12/03/2026
| Filled | Medication | Directions on label | Qty | Days |
| 10/26/2026 | {{furo:Furosemide 20 mg}} | {{furo:1 tablet daily}} | 30 | 30 |
| 10/26/2026 | Carvedilol 12.5 mg | 1 tablet twice a day | 60 | 30 |
| 10/26/2026 | Lisinopril 20 mg | 1 tablet daily | 30 | 30 |
| 10/26/2026 | Spironolactone 25 mg | 1 tablet daily | 30 | 30 |
| 10/26/2026 | Empagliflozin 10 mg | 1 tablet daily | 30 | 30 |
| 10/28/2026 | Metformin 1000 mg | 1 tablet twice a day | 180 | 90 |
| 10/28/2026 | Atorvastatin 20 mg | 1 tablet at bedtime | 90 | 90 |
| 11/12/2026 | {{carv:Carvedilol 6.25 mg}} | 1 tablet twice a day | 60 | 30 |
| 11/24/2026 | {{furo:Furosemide 20 mg}} | {{furo:1 tablet daily}} | 30 | 30 |
| 11/24/2026 | Lisinopril 20 mg | 1 tablet daily | 30 | 30 |
| 11/24/2026 | Spironolactone 25 mg | 1 tablet daily | 30 | 30 |
| 11/24/2026 | Empagliflozin 10 mg | 1 tablet daily | 30 | 30 |

Pharmacist: J. Mbeki-Larsen, RPh
^ Printed at the patient's request. Shows only prescriptions filled at this store.""",
            title="PRESCRIPTION RECORD",
        ),
        DISCHARGE,
        pages(
            "echo_report",
            HOSPITAL,
            P,
            """**Exam date:** 10/20/2026   **Ordered by:** I. Bellerose, MD   **Indication:** heart failure

| Measurement | Result | Usual |
| LV ejection fraction (biplane) | {{ef:25%}} | 52 to 72% |
| LV end-diastolic diameter | 6.8 cm | 4.2 to 5.8 cm |
| LV end-systolic diameter | 5.9 cm | 2.5 to 4.0 cm |
| Left atrium, volume index | 48 mL/m2 | under 35 mL/m2 |
| RV systolic pressure | 46 mmHg | under 35 mmHg |

## Findings
Left ventricle severely dilated with thin walls and global hypokinesis, no thrombus seen with contrast agent. Right ventricle
mildly enlarged with mildly reduced function. Moderate functional mitral regurgitation. Mild tricuspid regurgitation. No
pericardial effusion. Inferior vena cava 2.4 cm with poor collapse.

## Impression
1. {{ef:Severely reduced left ventricular systolic function, ejection fraction 25%.}}
2. Moderate functional mitral regurgitation.
3. Raised right-sided pressures.

Read by: Genevieve Okafor-Lindh, MD, 10/20/2026 17:31""",
            title="TRANSTHORACIC ECHOCARDIOGRAM",
            damage="bad",
            mrn=HOSPITAL_MRN,
        ),
        ecg(
            HOSPITAL,
            P,
            "10/19/2026 14:08",
            "96 bpm | 172 ms | 114 ms | 372 / 470 ms | -24 degrees",
            "Sinus rhythm.\nLeft atrial enlargement.\nIncomplete left bundle branch block.",
            "G. Okafor-Lindh, MD, 10/20/2026 08:10",
        ),
        med_list(
            CLINIC,
            P,
            "12/02/2026",
            """Furosemide | {{furo:20 mg}} | {{furo:1 tablet once a day}} | 10/26/2026
            Carvedilol | {{carv:6.25 mg}} | 1 tablet twice a day | 11/12/2026
            Lisinopril | 20 mg | 1 tablet once a day | 10/26/2026
            Spironolactone | 25 mg | 1 tablet once a day | 10/26/2026
            Empagliflozin | 10 mg | 1 tablet once a day | 10/26/2026
            Metformin | 1000 mg | 1 tablet twice a day | 2018
            Atorvastatin | 20 mg | 1 tablet at bedtime | 2018""",
            "No known drug allergies",
            "**Over the counter:** None\n\n**Pharmacy:** Cannery Street Pharmacy, (555) 012-3455",
        ),
        pages(
            "office_note",
            CLINIC,
            P,
            """**Visit date:** 11/12/2026   **Provider:** Winifred Osterhaus, DO   **Type:** Follow-up

## Subjective
Feels much better than before the hospital. One pillow. Walks the dog half a mile. But lightheaded several times a day for the past
week and nearly fell in the shower. Home pulse readings in the 40s.

## Objective
| BP | Pulse | Resp | SpO2 | Weight |
| 98/60 | 44, regular | 16 | 97% RA | {{weight:204 lb}} |

Comfortable. Lungs clear. No edema. ECG in the office: sinus bradycardia at 44, no block.

## Assessment and plan
**1. Slow heart rate on carvedilol.** {{carv:Reduce carvedilol from 12.5 mg to 6.25 mg twice a day because of a pulse of 44 with lightheadedness.}}
Nurse check in one week.

**2. Heart failure.** Weight up a little from discharge. Watch. Continue the rest.

**3. Labs today.**

Electronically signed by Winifred Osterhaus, DO, 11/12/2026 10:02 AM

## Nurse check, 11/19/2026
Pulse 62, BP 110/68. No more lightheadedness. R. Ferreira, RN""",
            title="OFFICE VISIT",
        ),
        labs(
            LAB,
            P,
            "11/12/2026 09:40",
            "W. Osterhaus, DO",
            panel("5.3#potassium", "1.4", "55", "27", "137"),
            "Reported 11/12/2026 18:20.",
        ),
        Borrowed(
            "lab_report",
            "tables/template_11_sample_3_tables",
            patient="Angela R. Fontaine",
            whole_page="stray",
        ),
        labs(
            HOSPITAL,
            P,
            "10/25/2026 05:15",
            "I. Bellerose, MD",
            panel("4.6#potassium", "1.2", "67", "24", "138")
            | {
                "Cardiac": {"NT-proBNP": "1840"},
                "Blood count": {"WBC": "7.0", "Hemoglobin": "14.1", "Platelets": "240"},
            },
            damage="bad",
        ),
        pages(
            "procedure_report",
            HOSPITAL,
            P,
            """**Date:** 10/22/2026   **Operator:** Anselm Furukawa, MD   **Access:** right radial artery

## Indication
New severe cardiomyopathy, to look for coronary disease.

## Findings
| Vessel | Finding |
| Left main | Normal |
| Left anterior descending | Minor irregularities, less than 20% |
| Circumflex | Normal |
| Right coronary | Dominant, minor irregularities |

Left ventricular end-diastolic pressure 24 mmHg. No gradient across the aortic valve. Contrast 55 mL. Fluoroscopy 4.1 minutes.

## Conclusion
No obstructive coronary artery disease. The cardiomyopathy is nonischemic. Treat with medicines.

No complications. Compression band removed at 4 hours, good pulse.

Electronically signed by Anselm Furukawa, MD, 10/22/2026 15:50""",
            title="CORONARY ANGIOGRAPHY",
            mrn=HOSPITAL_MRN,
        ),
        vitals(
            HOSPITAL,
            P,
            "10/24/2026",
            "4 West",
            70,
            114,
            96,
            "Walked the hall three times with no shortness of breath. Sister present for teaching on daily weights. Slept in a "
            "recliner by choice.",
        ),
        mar(
            HOSPITAL,
            P,
            "10/24/2026",
            "No known drug allergies",
            """Furosemide | 40 mg by mouth | 08:05 G
            Carvedilol | 12.5 mg by mouth | 08:05 G, 20:10 G
            Lisinopril | 20 mg by mouth | 08:05 G
            Spironolactone | 25 mg by mouth | 08:05 G
            Empagliflozin | 10 mg by mouth | 08:05 G
            Atorvastatin | 20 mg by mouth | 21:00 G
            Enoxaparin | 40 mg under the skin | 09:00 G
            Insulin lispro | sliding scale | 12:10 G 2 units""",
            "Metformin held during the stay because of contrast, to restart at discharge.",
        ),
        pages(
            "nutrition_note",
            HOSPITAL,
            P,
            """**Date:** 10/23/2026   **Dietitian:** Paloma Reinholt, RD

## Reason for visit
Teaching on a 2,000 mg sodium diet for heart failure, with diabetes.

## Diet history
Ate at truck stops two or three times a day. Typical day: sausage biscuit, canned chili, burger and fries, pickles. Estimated
sodium 6,000 mg a day. Four to six beers most nights.

## Teaching done
Reading labels. Foods to avoid: canned soup, deli meat, pickles, frozen dinners, salty snacks. Seasoning without salt. Avoid salt
substitutes, which contain potassium. Fluid limit of 2 liters a day. Carbohydrate portions at each meal.

## Understanding
Named five high-sodium foods and read a label correctly. Sister will shop and cook. Motivated by getting back to work.

## Plan
Handouts given. Outpatient dietitian visit offered and declined for now.

Electronically signed by Paloma Reinholt, RD, 10/23/2026 14:25""",
            title="NUTRITION CONSULTATION",
            mrn=HOSPITAL_MRN,
        ),
        duplicate(DISCHARGE, 1),
        face_sheet(
            CLINIC,
            P,
            "14 Ferry Landing, Riverfork, OR 97999",
            "(555) 012-3477",
            "Teamway Health Plan, group 2280",
            "Concetta Abbatangelo, sister, (555) 012-3478",
            DOCTOR,
        ),
        release(CLINIC, P, "Harbor Point Cardiology", "12/02/2026"),
    ),
    findings=(
        Finding(
            "ef",
            "conflict",
            "The referral letter gives an ejection fraction of 45%. The 10/20/2026 echo measured 25%.",
        ),
        Finding(
            "furo",
            "conflict",
            "Furosemide was 40 mg daily at discharge, but the pharmacy filled 20 mg daily and the office list says "
            "20 mg, with no reason recorded.",
        ),
        Finding(
            "weight",
            "trend",
            "Weight has climbed from 198 lb at discharge (10/25/2026) to 204 lb (11/12) and 211 lb (12/02).",
        ),
        Finding(
            "potassium",
            "trend",
            "Potassium is rising: 4.6 (10/25/2026), 5.3 (11/12), 5.9 (12/02), on lisinopril and spironolactone.",
        ),
        Finding(
            "sleep",
            "open_followup",
            "A sleep study was recommended within 4 weeks of the October discharge. Nothing shows it was arranged.",
        ),
        Finding("stray", "misfiled_page", "A lab report belongs to another patient, Angela R. Fontaine."),
    ),
    decoys=(
        Decoy(
            "carv",
            "Carvedilol is 12.5 mg at discharge and 6.25 mg on the office list.",
            "Reduced on purpose on 11/12/2026 for a pulse of 44 with lightheadedness.",
        ),
    ),
)
