"""Palpitations in a 34-year-old who is 14 weeks pregnant.

Two offices don't know about each other's records: primary care still lists lisinopril, and the
falling TSH is spread over three labs. Some records carry her maiden name, which is not an error.
"""

from evals.packets.case import Decoy, Finding, Packet
from evals.packets.forms import (
    Person,
    Site,
    cover,
    ecg,
    face_sheet,
    labs,
    letter,
    med_list,
    pages,
    release,
    unreadable,
)

P = Person("Imogen Castellane", "03/14/1992", "F", "JH-16204")
MAIDEN = Person("Imogen Farrow", "03/14/1992", "F", "JH-16204")
CLINIC = Site("Juniper Hill Family Practice", "350 Aspen Way, Juniper Hill, CO 81999", "(555) 015-2200")
OBSTETRICS = Site("High Mesa Women's Health", "18 Columbine Court, Juniper Hill, CO 81999", "(555) 015-4700", "serif")
HOSPITAL = Site("San Alder Hospital", "5000 Mesa Boulevard, Juniper Hill, CO 81999", "(555) 015-9000", "serif")
LAB = Site("Front Range Medical Laboratory", "72 Assay Street, Juniper Hill, CO 81999", "(555) 015-6100", "mono")
DOCTOR = "Marisol Ekwueme, MD"

PACKET = Packet(
    id="p07_palpitations",
    split="held_out",
    patient=P.name,
    birth_date="1992-03-14",
    reason="Palpitations in pregnancy with a family history of sudden death",
    fax_line="12/09/2026 15:20   HIGH MESA WOMENS HEALTH   (555) 015-4701",
    documents=(
        cover(
            OBSTETRICS,
            "Harbor Point Cardiology, new patients",
            "Anneliese, referral coordinator",
            "12/09/2026",
            "I. Castellane, 14 weeks, palpitations",
            """Pregnant patient with palpitations, please see within two weeks. Some of the older records from Juniper Hill are
under her maiden name, {{maiden:Farrow. She married in May 2026.}} Same date of birth.""",
        ),
        letter(
            OBSTETRICS,
            P,
            "December 8, 2026",
            "Harbor Point Cardiology",
            "Theodora Blackwood-Nair, MD",
            """Dear colleague,

I would be grateful if you would see Mrs. Castellane, a 34-year-old middle school science teacher in her first pregnancy, now 14
weeks. For about two months she has had bursts of fast heartbeat lasting 5 to 30 minutes, several times a week, at rest as
well as with activity. She has felt faint twice with them but has not passed out.

She tells me that her brother died suddenly at 27 while swimming and that no cause was ever found. Her father is well.

{{monitor:I have enclosed the report of the 14-day patch monitor she wore in November.}} Her ECG is also enclosed. She feels hot and is
eating well but has lost a little weight, which I had put down to early pregnancy.

I would value your advice on the cause, on safe treatment in pregnancy, and on whether labor needs any special precautions. I
have not started any medicine for this.""",
        ),
        pages(
            "obstetric_note",
            OBSTETRICS,
            P,
            """**Visit date:** 12/07/2026   **Provider:** Theodora Blackwood-Nair, MD   **Type:** Prenatal visit

**{{acei:Pregnancy: first, 14 weeks 1 day}}**   **Due date:** 06/06/2027 by first-trimester ultrasound

## Subjective
Nausea gone. Palpitations several times a week, with two near-faints. Hot all the time, hands shake when she writes on the board.
No bleeding or cramps.

## Objective
| BP | Pulse | Weight | Change | Fetal heart |
| 124/68 | 108, regular | 127 lb | down 5 lb since the first visit | 162 |

Warm, slightly tremulous. Thyroid looks a little full. Heart fast, no murmur. Lungs clear. Uterus the right size for dates.

## Assessment and plan
**1. Pregnancy, 14 weeks.** Going well. Anatomy scan at 20 weeks. Prenatal vitamin with iodine.

**2. Palpitations.** Cardiology referral. Labs today.

**3. Family history of sudden death.** Mention to cardiology.

**4. Blood pressure.** Normal. She says she had "borderline" readings before. Request records from primary care.

Return in 4 weeks.

Electronically signed by Theodora Blackwood-Nair, MD, 12/07/2026 10:50 AM""",
            title="PRENATAL VISIT",
        ),
        labs(
            LAB,
            P,
            "12/07/2026 11:15",
            "T. Blackwood-Nair, MD",
            {
                "Thyroid": {"TSH": "<0.01#tsh"},
                "Complete blood count": {
                    "WBC": "8.8",
                    "Hemoglobin": "11.9",
                    "Hematocrit": "35.6",
                    "Platelets": "236",
                },
                "Basic metabolic panel": {
                    "Glucose": "88",
                    "Creatinine": "0.5",
                    "eGFR": "126",
                    "Sodium": "137",
                    "Potassium": "3.9",
                    "Magnesium": "1.9",
                },
            },
            "Reference ranges are for adults who are not pregnant. Reported 12/08/2026 06:40.",
        ),
        med_list(
            CLINIC,
            P,
            "11/30/2026",
            """{{acei:Lisinopril}} | {{acei:10 mg}} | 1 tablet once a day | 02/2026
            Loratadine | 10 mg | 1 tablet as needed | 2019""",
            "Amoxicillin (hives as a child)",
            "**Last refill:** Lisinopril, 90 tablets, 11/02/2026\n\n"
            "^ Printed for release of records at the patient's request. Not reviewed with the patient at this printing.",
        ),
        ecg(
            OBSTETRICS,
            P,
            "12/07/2026 11:02",
            "112 bpm | 138 ms | 84 ms | 328 / 448 ms | 62 degrees",
            "Sinus tachycardia.\nNo pre-excitation. Normal QT interval for the rate.",
            "T. Blackwood-Nair, MD, 12/07/2026 11:20",
        ),
        unreadable(
            pages(
                "emergency_note",
                HOSPITAL,
                P,
                """**Arrived:** 11/21/2026 22:10   **Physician:** Rafferty Olumide, MD

## History
34-year-old, 11 weeks pregnant, with 25 minutes of fast heartbeat and near-fainting at home. Settled before arrival.

## Results
Pulse 106, sinus rhythm. Potassium 3.8. Troponin I below 0.04. Hemoglobin 12.0.

## Plan
Home. Fluids. See obstetrics and have the heart monitor result reviewed.""",
                title="EMERGENCY DEPARTMENT RECORD",
            ),
            "edpage",
        ),
        pages(
            "office_note",
            CLINIC,
            P,
            """**Visit date:** 09/14/2026   **Provider:** Marisol Ekwueme, MD   **Type:** Follow-up

## Subjective
Blood pressure check. Feels jittery since school started, blames coffee. Sleep is short. Married in May and has changed her name.
Hoping to start a family next year.

## Objective
| BP | Pulse | SpO2 | Weight |
| 118/70 | 94, regular | 99% RA | 134 lb |

Well. Heart regular. Lungs clear.

## Family history, updated
Brother died suddenly at 27 while swimming. Paternal aunt died in her sleep at 31. {{genes:Refer to cardiac genetics clinic for the family
history of sudden death.}}

## Assessment and plan
**1. Hypertension.** Controlled on lisinopril 10 mg. Told to call before trying for a baby, since it must be changed.

**2. Jitteriness.** Less coffee. Add a TSH to today's labs, since the last one was normal.

**3. Family history.** Referral as above.

Return in 6 months.

Electronically signed by Marisol Ekwueme, MD, 09/14/2026 4:20 PM""",
            title="OFFICE VISIT",
        ),
        labs(
            LAB,
            P,
            "09/14/2026 16:35",
            "M. Ekwueme, MD",
            {
                "Thyroid": {"TSH": "0.18#tsh"},
                "Basic metabolic panel": {
                    "Glucose": "91",
                    "Urea nitrogen": "12",
                    "Creatinine": "0.6",
                    "eGFR": "121",
                    "Sodium": "139",
                    "Potassium": "4.1",
                },
            },
            "Reported 09/15/2026 07:20.",
            damage="bad",
        ),
        pages(
            "office_note",
            CLINIC,
            MAIDEN,
            """**Visit date:** 02/10/2026   **Provider:** Marisol Ekwueme, MD   **Type:** Annual visit

## Subjective
Feels well. Running 15 miles a week. Home blood pressures 140s over 90s for a month, as her father's were at her age.

## Objective
| BP | Pulse | SpO2 | Weight | BMI |
| 146/92, repeat 142/90 | 66, regular | 99% RA | 138 lb | 22.9 |

Normal examination. No murmur. Thyroid not enlarged.

## Assessment and plan
**1. Hypertension, new.** {{acei:Start lisinopril 10 mg daily.}} Not pregnant, using an IUD. Kidney function and potassium normal.

**2. Contraception.** IUD due to come out this summer. She will decide then.

**3. Prevention.** Cervical screening 2025, normal. Flu vaccine given last fall. Tetanus 2021.

Return in 6 months.

Electronically signed by Marisol Ekwueme, MD, 02/10/2026 9:44 AM""",
            title="ANNUAL VISIT",
        ),
        labs(
            LAB,
            MAIDEN,
            "02/10/2026 10:00",
            "M. Ekwueme, MD",
            {
                "Thyroid": {"TSH": "1.40#tsh"},
                "Lipid panel": {
                    "Total cholesterol": "171",
                    "LDL cholesterol": "92",
                    "HDL cholesterol": "63",
                    "Triglycerides": "80",
                },
                "Basic metabolic panel": {"Creatinine": "0.6", "eGFR": "121", "Potassium": "4.2"},
            },
            "Reported 02/10/2026 18:15.",
        ),
        pages(
            "imaging_report",
            OBSTETRICS,
            P,
            """**Exam date:** 11/13/2026   **Ordered by:** T. Blackwood-Nair, MD   **Exam:** First-trimester ultrasound

| Measurement | Result |
| Crown-rump length | 38 mm |
| Gestational age by ultrasound | 10 weeks 5 days |
| Fetal heart rate | 171 per minute |
| Number | Single |
| Due date | 06/06/2027 |

## Findings
Single live pregnancy in the uterus. Yolk sac normal. Both ovaries seen and normal. No free fluid. No bleeding behind the sac.

## Impression
Single live pregnancy, 10 weeks 5 days.

Read by: Theodora Blackwood-Nair, MD, 11/13/2026 14:30""",
            title="ULTRASOUND REPORT",
        ),
        pages(
            "obstetric_note",
            OBSTETRICS,
            P,
            """**Visit date:** 11/13/2026   **Provider:** Cordelia Vance-Adeyo, CNM   **Type:** First prenatal visit

## History
First pregnancy, planned, sooner than expected after the IUD was removed in August. Last period 08/30/2026. Nausea most mornings.
Heart races at times, about three times a week.

## Health history
High blood pressure "earlier this year". No diabetes, asthma, clots or thyroid trouble that she knows of. No operations. Never
smoked. No alcohol since the test.

## Medicines
Prenatal vitamin. {{acei:"A blood pressure pill", name not known, will bring the bottle.}}

## Objective
| BP | Pulse | Weight | BMI |
| 120/70 | 100, regular | 132 lb | 21.9 |

## Plan
1. Prenatal labs and first-trimester screening ordered.
2. 14-day patch heart monitor put on today.
3. Diet, exercise and warning signs reviewed. Booklet given.
4. Next visit with Dr. Blackwood-Nair in 3 to 4 weeks.

Electronically signed by Cordelia Vance-Adeyo, CNM, 11/13/2026 15:48""",
            title="PRENATAL VISIT",
            damage="bad",
        ),
        face_sheet(
            OBSTETRICS,
            P,
            "46 Switchback Road, Juniper Hill, CO 81999",
            "(555) 015-2271",
            "Mesa School District Health Plan",
            "Benedict Castellane, husband, (555) 015-2272",
            DOCTOR,
        ),
        release(CLINIC, P, "High Mesa Women's Health", "11/30/2026"),
    ),
    findings=(
        Finding(
            "acei",
            "conflict",
            "She is 14 weeks pregnant, and primary care still lists lisinopril 10 mg, refilled 11/02/2026. The "
            "obstetric notes don't name it.",
        ),
        Finding(
            "tsh",
            "trend",
            "TSH has fallen from 1.40 (02/10/2026) to 0.18 (09/14/2026) to below 0.01 (12/07/2026), with weight loss, "
            "tremor and a fast pulse. The referral letter doesn't mention it.",
        ),
        Finding(
            "monitor",
            "missing_document",
            "The letter says the 14-day patch monitor report is enclosed, but it isn't.",
            missing="14-day patch monitor report, November 2026",
        ),
        Finding(
            "genes",
            "open_followup",
            "Primary care planned a cardiac genetics referral on 09/14/2026 for a family history of sudden death "
            "(brother at 27, aunt at 31). Nothing shows it happened.",
        ),
        Finding("edpage", "unreadable_page", "One page, after the 12/07/2026 ECG, can't be read."),
    ),
    decoys=(
        Decoy(
            "maiden",
            "Some records are for Imogen Farrow.",
            "The same patient under her maiden name, with the same birth date and record number.",
        ),
    ),
)
