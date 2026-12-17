"""Fainting and a murmur in an 81-year-old: aortic stenosis that has become severe.

The trap is that each echo is read on its own and only the series shows the change. The
contrast allergy matters because the next step is a CT or a catheterization.
"""

from evals.packets.case import Decoy, Document, Finding, Packet
from evals.packets.forms import (
    Person,
    Site,
    cover,
    duplicate,
    ecg,
    face_sheet,
    labs,
    letter,
    med_list,
    pages,
    release,
    unreadable,
)

P = Person("Odalys Fennimore", "07/22/1945", "F", "CW-55102")
CLINIC = Site("Copperwood Internal Medicine", "12 Tannery Lane, Copperwood, VT 05999", "(555) 011-2300")
HOSPITAL = Site("Mount Adair Community Hospital", "900 Ridge Road, Copperwood, VT 05999", "(555) 011-7700", "serif")
HEART = Site("Adair Echocardiography Service", "902 Ridge Road, Copperwood, VT 05999", "(555) 011-7750", "serif")
LAB = Site("Green Valley Laboratories", "4 Millrace Court, Copperwood, VT 05999", "(555) 011-6010", "mono")
DOCTOR = "Samuel Vantongeren, MD"


def echo(date: str, speed: str, gradient: str, area: str, impression: str, reader: str) -> Document:
    return pages(
        "echo_report",
        HEART,
        P,
        f"""**Exam date:** {date}   **Ordered by:** S. Vantongeren, MD   **Indication:** murmur

| Measurement | Result | Usual |
| LV ejection fraction | 60 to 65% | 55 to 70% |
| LV end-diastolic diameter | 4.4 cm | 3.8 to 5.2 cm |
| Septal thickness | 1.2 cm | 0.6 to 0.9 cm |
| Left atrium, volume index | 36 mL/m2 | under 35 mL/m2 |
| Aortic valve peak velocity | {{{{valve:{speed} m/s}}}} | under 2.0 m/s |
| Aortic valve mean gradient | {{{{valve:{gradient} mmHg}}}} | under 5 mmHg |
| Aortic valve area | {{{{valve:{area} cm2}}}} | over 2.0 cm2 |
| RV systolic pressure | 32 mmHg | under 35 mmHg |

## Findings
Left ventricle normal in size with mild concentric thickening. Wall motion normal. Right ventricle normal in size and
function. Aortic valve has three calcified leaflets with reduced opening. Trace aortic regurgitation. Mitral annular
calcification with mild regurgitation. No pericardial effusion. Aortic root 3.3 cm.

## Impression
{impression}

Read by: {reader}""",
        title="TRANSTHORACIC ECHOCARDIOGRAM",
    )


ECHO_2026 = echo(
    "11/24/2026",
    "4.2",
    "43",
    "0.8",
    "1. Calcified aortic valve with stenosis, measurements as above.\n"
    "2. Normal left ventricular systolic function.\n3. Mild mitral regurgitation.",
    "Beatrix Halloran, MD, 11/24/2026 16:05",
)
ECHO_2025 = echo(
    "10/14/2025",
    "3.5",
    "29",
    "1.1",
    "1. Moderate aortic stenosis.\n2. Normal left ventricular systolic function.\n"
    "3. Mild mitral regurgitation.",
    "Beatrix Halloran, MD, 10/14/2025 11:40",
)
ECHO_2024 = echo(
    "09/03/2024",
    "2.9",
    "19",
    "1.5",
    "1. Mild aortic stenosis.\n2. Normal left ventricular systolic function.\n"
    "3. Mild mitral regurgitation.",
    "Osric Pemberton, MD, 09/03/2024 09:15",
)

ED_NOTE = pages(
    "emergency_note",
    HOSPITAL,
    P,
    """**Arrived:** 11/16/2026 11:20   **Triage:** Level 2   **Physician:** Corwin Achebe, MD

## Chief complaint
Passed out at home.

## History
81-year-old woman brought by ambulance after a brief loss of consciousness. She was carrying laundry up from the basement,
felt lightheaded near the top and woke on the landing. Her daughter heard the fall and reached her within a minute.
No shaking, tongue biting or incontinence. Clear-headed straight away. No chest pain before or after. She has had
two near-faints on hills since August, which she put down to the heat.

## Past history
Heart murmur, followed by primary care. Hypertension. Osteoporosis. Cataract surgery both eyes.

## Medications
Per patient: lisinopril, alendronate, iron, calcium with vitamin D.

## Allergies
{{contrast:No known allergies}}

## Examination
| BP | Pulse | Resp | Temp | SpO2 | Weight |
| 108/64 | 72, regular | 16 | 98.0 F | 97% RA | {{weight:59.9 kg}} |

Alert, no distress. Bruise over the left hip, full range of motion. Neck not tender. Lungs clear. Harsh systolic murmur at
the right upper sternal border, carried to the neck. Second heart sound soft. No focal weakness.""",
    """## Results
ECG: see the separate report. Troponin I below 0.04 twice, three hours apart. Glucose 104. Sodium 139. Creatinine 0.9.
X-ray of the left hip: no fracture. CT of the head without contrast: no bleeding or acute change, age-related volume loss.

Orthostatic readings: lying 112/66, standing 96/60 after three minutes, mildly lightheaded.

## Course
Observed for six hours on the monitor without arrhythmia. Walked with a steady gait. Offered admission for observation and
preferred to go home with her daughter, who will stay for the week. The risk of another faint was explained to both.

## Impression
Fainting on exertion in a patient with a murmur suggesting aortic stenosis. Cause not settled.

## Plan
1. Home with family. No driving, ladders or basement stairs.
2. Echocardiogram within two weeks through primary care.
3. Cardiology referral, soon.
4. Come back for any further faint, chest pain or breathlessness.

Electronically signed by Corwin Achebe, MD, 11/16/2026 18:02""",
    title="EMERGENCY DEPARTMENT RECORD",
)

PACKET = Packet(
    id="p02_aortic_stenosis",
    split="dev",
    patient=P.name,
    birth_date="1945-07-22",
    reason="Fainting on exertion with an aortic valve murmur",
    fax_line="12/03/2026 09:17   COPPERWOOD INTERNAL MED   (555) 011-2301",
    documents=(
        cover(
            CLINIC,
            "Harbor Point Cardiology, scheduling",
            "Lenore at the front desk",
            "12/03/2026",
            "O. Fennimore, new referral",
            """New referral, first available please. Her daughter Maribel does the driving and would like a call with the
appointment: (555) 011-2388. Echo reports for three years are in here.""",
            "fainted 11/16, please don't let this one sit",
        ),
        letter(
            CLINIC,
            P,
            "December 2, 2026",
            "New Patient Clinic\nHarbor Point Cardiology",
            DOCTOR,
            """Dear colleague,

Please see this delightful 81-year-old retired school librarian who fainted on November 16 while climbing her basement stairs.
She was seen at Mount Adair, watched for six hours and sent home. She has had no further faints but is wary of stairs now and
has slowed down a good deal since the summer.

I have followed a systolic murmur for several years. She has had regular echocardiograms and the latest was done last week.
The reports are attached for your review. I would value your opinion on whether the valve explains the faint and what should
be done about it. She is independent, sharp, and says she would accept a procedure if it let her keep her garden.

She has hypertension and osteoporosis. Since the faint her blood pressure has run low, so I have adjusted her treatment.""",
            """{{carotid:The carotid ultrasound from November 20 is also enclosed}}, as I wondered about a bruit, though it may well be the
murmur that I am hearing.

She lives alone in a two-story house. Her daughter, Maribel, is ten minutes away and is her health care proxy. She has never
smoked and has a small sherry on Sundays. There is no family history of early heart disease.

Please let me know if she needs anything else done before you see her. I am away from December 21 to January 4 and my
partner Dr. Iyer will cover.""",
        ),
        face_sheet(
            CLINIC,
            P,
            "31 Larkspur Hill, Copperwood, VT 05999",
            "(555) 011-2377",
            "Medicare with Granite State supplement",
            "Maribel Fennimore-Dacosta, daughter, (555) 011-2388",
            DOCTOR,
        ),
        pages(
            "office_note",
            CLINIC,
            P,
            """**Visit date:** 12/01/2026   **Provider:** Samuel Vantongeren, MD   **Type:** Emergency visit follow-up

## Subjective
Seen after her emergency visit on 11/16 for a faint on the stairs. No more faints. Lightheaded on standing most mornings. Gets
breathless carrying groceries in, which is new this year. No chest pain. No palpitations. Hip bruise fading. Eating well.

## Review of systems
No fever, weight loss, cough, abdominal pain, black stools, urinary trouble, rash, headache or weakness. Sleeps well on one
pillow. Mood good, though frustrated at being told not to drive.

## Objective
| BP | Pulse | Resp | Temp | SpO2 | Weight |
| 102/62 sitting, 92/58 standing | 70, regular | 16 | 97.8 F | 97% RA | {{weight:132 lb}} |

Well groomed, quick to answer. Pale conjunctivae. Carotid upstroke slow. Harsh grade 3 systolic murmur, loudest at the
right upper sternal border, heard in the neck on both sides. Lungs clear. No ankle swelling. Gait steady, no aid.

## Screening
| Item | Result |
| PHQ-2 | 0 |
| Falls in the past year | 1, with injury |
| Mini-Cog | 5 of 5 |
| Lives alone | Yes |""",
            """## Assessment and plan
**1. Fainting on exertion with aortic valve disease.** Echo done last week, report just in. Refer to cardiology, soon. No driving,
no heavy lifting, avoid the basement.

**2. Hypertension, now low readings.** {{lisin:Stop lisinopril today because of low blood pressure and lightheadedness on standing.}}
Home readings twice a day, call if above 160.

**3. Osteoporosis.** Continue alendronate weekly, calcium and vitamin D. Bone density due in 2027.

**4. Hip bruise.** Healing. Acetaminophen if needed.

Return in 4 weeks or after cardiology, whichever is first.

## After-visit instructions given
Stand up in stages. Drink a glass of water before getting out of bed. Keep the phone within reach. Call 911 for another faint,
chest pain or trouble breathing. Bring all bottles to the cardiology visit.

Electronically signed by Samuel Vantongeren, MD, 12/01/2026 5:20 PM""",
            title="OFFICE VISIT",
        ),
        med_list(
            CLINIC,
            P,
            "12/01/2026",
            """Alendronate | 70 mg | 1 tablet every Sunday morning | 04/2021
            Calcium with vitamin D | 600 mg / 400 units | 1 tablet twice a day | 04/2021
            Ferrous sulfate | 325 mg | 1 tablet every other day | 09/2026
            Acetaminophen | 500 mg | 1 to 2 tablets as needed | 11/2026""",
            "{{contrast:IODINATED CONTRAST DYE: hives and throat tightness, 2019}}",
            "**Stopped today:** {{lisin:Lisinopril 10 mg daily (low blood pressure)}}\n\n"
            "**Pharmacy:** Tannery Lane Drug, (555) 011-4040",
        ),
        ECHO_2026,
        labs(
            LAB,
            P,
            "09/15/2026 08:30",
            "S. Vantongeren, MD",
            {
                "Complete blood count": {
                    "WBC": "6.1",
                    "Hemoglobin": "9.8#anemia",
                    "Hematocrit": "30.4",
                    "MCV": "74",
                    "Platelets": "318",
                },
                "Iron studies": {"Ferritin": "9#anemia"},
                "Basic metabolic panel": {
                    "Glucose": "94",
                    "Urea nitrogen": "19",
                    "Creatinine": "0.8",
                    "eGFR": "74",
                    "Sodium": "140",
                    "Potassium": "4.3",
                },
            },
            "Reported 09/15/2026 14:10.",
        ),
        pages(
            "office_note",
            CLINIC,
            P,
            """**Visit date:** 09/17/2026   **Provider:** Samuel Vantongeren, MD   **Type:** Follow-up

## Subjective
Tired all summer. Two dizzy spells walking uphill in the heat, did not faint. Appetite fair. No visible bleeding. Last
colonoscopy was in 2009 and was normal.

## Objective
| BP | Pulse | SpO2 | Weight |
| 128/72 | 74, regular | 98% RA | 134 lb |

Pale. Murmur unchanged to my ear. Abdomen soft, no mass. Rectal exam: brown stool.

## Assessment and plan
**1. Iron deficiency anemia, new.** {{anemia:Refer to gastroenterology for upper and lower endoscopy.}} Start iron every other day.

**2. Aortic valve disease.** Echo is due this fall. Will order.

**3. Hypertension.** Good. Continue lisinopril 10 mg.

**4. Vaccines.** High-dose flu vaccine given. RSV vaccine given in 2025.

Return in 3 months.

Electronically signed by Samuel Vantongeren, MD, 09/17/2026 11:48 AM""",
            title="OFFICE VISIT",
        ),
        ED_NOTE,
        unreadable(
            ecg(
                HOSPITAL,
                P,
                "11/16/2026 11:31",
                "74 bpm | 188 ms | 96 ms | 398 / 441 ms | -12 degrees",
                "Sinus rhythm.\nLeft ventricular hypertrophy with secondary ST and T wave changes.",
                "C. Achebe, MD, 11/16/2026 11:52",
            ),
            "edecg",
        ),
        ECHO_2025,
        labs(
            LAB,
            P,
            "11/30/2026 10:05",
            "S. Vantongeren, MD",
            {
                "Basic metabolic panel": {
                    "Glucose": "97",
                    "Urea nitrogen": "21",
                    "Creatinine": "0.9",
                    "eGFR": "64",
                    "Sodium": "138",
                    "Potassium": "4.5",
                    "Chloride": "103",
                    "Carbon dioxide": "26",
                    "Calcium": "9.3",
                },
                "Other": {"Hemoglobin": "9.7#anemia"},
            },
            "Reported 11/30/2026 15:42.",
            damage="bad",
        ),
        duplicate(ED_NOTE, 2),
        ECHO_2024,
        release(CLINIC, P, "Harbor Point Cardiology", "12/01/2026"),
    ),
    findings=(
        Finding(
            "valve",
            "trend",
            "Aortic stenosis has progressed to the severe range: mean gradient 19, 29, then 43 mmHg and valve area "
            "1.5, 1.1, then 0.8 cm2 (09/2024, 10/2025, 11/2026). The latest report doesn't name a severity.",
        ),
        Finding(
            "contrast",
            "conflict",
            "The office lists an allergy to iodinated contrast (hives and throat tightness, 2019). The emergency "
            "record says no known allergies.",
        ),
        Finding(
            "anemia",
            "open_followup",
            "Iron deficiency anemia (hemoglobin 9.8, ferritin 9 in 09/2026, still 9.7 on 11/30). A gastroenterology "
            "referral was planned, and nothing shows it happened.",
        ),
        Finding(
            "carotid",
            "missing_document",
            "The letter says the 11/20/2026 carotid ultrasound is enclosed, but it isn't.",
            missing="Carotid ultrasound report, 11/20/2026",
        ),
        Finding("edecg", "unreadable_page", "One page, after the emergency record, can't be read."),
    ),
    decoys=(
        Decoy(
            "lisin",
            "Lisinopril is in earlier records but not on the current list.",
            "Stopped on purpose on 12/01/2026 for low blood pressure.",
        ),
        Decoy(
            "weight",
            "Her weight is 59.9 in one record and 132 in another.",
            "The same weight in kilograms and pounds.",
        ),
    ),
)
