"""Swollen legs and breathlessness in a 77-year-old with atrial fibrillation.

Three offices manage her medicines. Digoxin is listed at two doses, a high level was never
repeated, and her blood count is drifting down on a blood thinner.
"""

from evals.packets.case import Borrowed, Decoy, Finding, Packet
from evals.packets.forms import (
    Person,
    Site,
    consent,
    cover,
    duplicate,
    ecg,
    face_sheet,
    labs,
    letter,
    mar,
    med_list,
    misfiled,
    pages,
    release,
    unreadable,
    vitals,
)

P = Person("Wilhelmina Drosdov", "01/25/1949", "F", "HL-09917")
OTHER = Person("Wilma Drozd", "12/25/1941", "F", "HL-02286")
CLINIC = Site("Harrow Lake Internists", "66 Boathouse Road, Harrow Lake, MI 49999", "(555) 018-2100")
HOSPITAL = Site("Harrow Lake Memorial Hospital", "1000 Birchmont Drive, Harrow Lake, MI 49999", "(555) 018-7000", "serif")
LUNG = Site("Northern Lung Associates", "1010 Birchmont Drive, Harrow Lake, MI 49999", "(555) 018-5500", "serif")
LAB = Site("Great Lakes Pathology and Laboratory", "8 Tamarack Street, Harrow Lake, MI 49999", "(555) 018-6600", "mono")
HOME = Site("Lakeshore Home Nursing", "240 Pier Street, Harrow Lake, MI 49999", "(555) 018-4040")
DOCTOR = "Barnaby Ostrowski, MD"
LIST_ALLERGY = "Penicillin (rash)"


def counts(hemoglobin: str, hematocrit: str, mcv: str, platelets: str) -> dict[str, str]:
    return {
        "WBC": "6.4",
        "Hemoglobin": hemoglobin,
        "Hematocrit": hematocrit,
        "MCV": mcv,
        "Platelets": platelets,
    }


DISCHARGE = pages(
    "discharge_summary",
    HOSPITAL,
    P,
    """**Admitted:** 09/08/2026   **Discharged:** 09/13/2026   **Attending:** Clementine Arkwright, MD

## Principal diagnosis
Right-sided heart failure with fluid overload

## Other diagnoses
Permanent atrial fibrillation. Pulmonary hypertension, cause being worked up. COPD, mild. Hypertension. Chronic kidney disease stage 3.

## Presentation
77-year-old retired seamstress with two months of leg swelling to the thighs, a 20 lb gain, and breathlessness crossing a room.

## Hospital course
{{loss:Treated with intravenous furosemide and lost 20 lb,}} from 171 to 151. Echocardiogram showed normal left-sided function with an enlarged right
ventricle and high pulmonary pressure. CT angiography showed no lung clots. {{dilt:Diltiazem was stopped because it can worsen swelling,}} and
digoxin was started for rate control, with resting rates in the 70s at discharge.

A right heart catheterization was done on 09/11/2026 to measure the lung pressures. See the separate report.

Kidney function was stable with creatinine 1.3. Seen by physical therapy and cleared to go home with nursing visits.""",
    """## Discharge medications
| Medication | Dose and instructions | Status |
| Digoxin | {{digoxin:0.125 mg by mouth once a day}} | NEW |
| Torsemide | 20 mg by mouth once a day | NEW |
| Rivaroxaban | 15 mg by mouth with the evening meal | Continue |
| Metoprolol succinate | 50 mg by mouth once a day | Continue |
| Tiotropium inhaler | 2 puffs once a day | Continue |
| Diltiazem | 180 mg | {{dilt:STOP}} |

**Discharge weight:** {{loss:151 lb}}

## Follow-up
1. Primary care in 7 days with kidney function, potassium and a digoxin level.
2. Northern Lung Associates in 3 to 4 weeks.
3. Cardiology referral through primary care.
4. Home nursing twice a week for a month.

## Condition at discharge
Good. Walking 150 feet with a walker. BP 118/66, pulse 74, oxygen 93% on room air.

Electronically signed by Clementine Arkwright, MD, 09/13/2026 12:40""",
    title="DISCHARGE SUMMARY",
)

PACKET = Packet(
    id="p10_right_heart",
    split="held_out",
    patient=P.name,
    birth_date="1949-01-25",
    reason="Right-sided heart failure and pulmonary hypertension with atrial fibrillation",
    fax_line="12/07/2026 12:31   HARROW LAKE INTERNISTS   (555) 018-2101",
    documents=(
        cover(
            CLINIC,
            "Harbor Point Cardiology, new referrals",
            "Philomena, front office",
            "12/07/2026",
            "W. Drosdov, heart failure and lung pressure",
            """Records for Mrs. Drosdov, from us, the hospital, the lung doctor and home nursing. She uses a walker and needs a ride,
so please give us a week of notice. Her niece Galina handles appointments.""",
        ),
        letter(
            CLINIC,
            P,
            "December 4, 2026",
            "Harbor Point Cardiology",
            DOCTOR,
            """Dear colleague,

I would be grateful for your help with Mrs. Drosdov, a 77-year-old retired seamstress with permanent atrial fibrillation and right-sided
heart failure. She was in the hospital for five days in September with a great deal of fluid and has been much better since on
torsemide. Her legs are nearly down to their usual size.

She was found to have high pressure in the lungs. {{rhc:The right heart catheterization report is attached.}} The lung clinic does not
think her mild COPD explains it.

In the last month she has been more tired, with poor appetite and some nausea. She says colors look "off". I have put this down to
low mood after a difficult autumn. Her heart rate has been on the slow side.""",
            """My questions are:

1. What is causing the high lung pressure, and does it need its own treatment?
2. Is her rate control right?
3. Is there anything to be done about the leaking tricuspid valve?

She lives alone in a ground-floor apartment. Her niece, Galina, visits most days and fills her pill box. She stopped smoking in 1998
after 25 pack-years. She does not drink. Her wish is to stay in her own home and to avoid big operations.

She has had a home nurse since September, and those notes are included.""",
        ),
        pages(
            "office_note",
            CLINIC,
            P,
            """**Visit date:** 12/03/2026   **Provider:** Barnaby Ostrowski, MD   **Type:** Follow-up

## Subjective
Tired. Eats half of what she used to. Some nausea, no vomiting. Says the television looks yellowish. No faints or falls. Breathing better
than in the summer, sleeps on two pillows. Stools "dark since the iron", though {{anemia:she is not taking iron now.}}

## Objective
| BP | Pulse | Resp | Temp | SpO2 | Weight |
| 112/60 | 52, irregular | 16 | 97.6 F | 93% RA | {{loss:146 lb}} |

Pale, quiet, answers well. Neck veins up with V waves. Heart slow and irregular, soft murmur at the lower left sternal edge. Lungs
clear, breath sounds reduced. Liver edge one finger below the ribs. Trace swelling at the ankles.

## Assessment and plan
**1. Right heart failure.** {{loss:Weight down from 171 lb before the hospital to 146 lb with the diuretic, which was the aim.}} Continue torsemide 20 mg.

**2. Atrial fibrillation.** Rate slow today but no symptoms from it. Continue digoxin, metoprolol and rivaroxaban.

**3. Poor appetite and low mood.** PHQ-9 score 7. Meal supplements. Recheck in a month.

**4. Pulmonary hypertension.** Cardiology referral.

Labs today.

Electronically signed by Barnaby Ostrowski, MD, 12/03/2026 4:02 PM""",
            title="OFFICE VISIT",
        ),
        med_list(
            CLINIC,
            P,
            "12/03/2026",
            """Digoxin | {{digoxin:0.25 mg}} | {{digoxin:1 tablet once a day}} | 09/2026
            Torsemide | 20 mg | 1 tablet once a day | 09/2026
            Rivaroxaban | 15 mg | 1 tablet with the evening meal | 2021
            Metoprolol succinate ER | 50 mg | 1 tablet once a day | 2021
            Tiotropium inhaler | 2.5 mcg | 2 puffs once a day | 2020
            Vitamin D | 1000 units | 1 tablet once a day | 2017""",
            LIST_ALLERGY,
            "**Stopped:** {{dilt:Diltiazem 180 mg (09/2026, leg swelling)}}. Ferrous sulfate (2025, constipation)",
        ),
        labs(
            LAB,
            P,
            "12/03/2026 16:30",
            "B. Ostrowski, MD",
            {
                "Complete blood count": counts("9.6#anemia", "30.1", "77", "291"),
                "Basic metabolic panel": {
                    "Glucose": "95",
                    "Urea nitrogen": "33",
                    "Creatinine": "1.4",
                    "eGFR": "39",
                    "Sodium": "137",
                    "Potassium": "3.6",
                    "Chloride": "97",
                    "Carbon dioxide": "30",
                },
            },
            "Reported 12/04/2026 07:10.",
        ),
        DISCHARGE,
        misfiled(
            ecg(
                HOSPITAL,
                OTHER,
                "09/10/2026 09:12",
                "68 bpm | 212 ms | 142 ms | 440 / 468 ms | -35 degrees",
                "Sinus rhythm with first-degree AV block.\nLeft bundle branch block.\nNo change from 2025.",
                "C. Arkwright, MD, 09/10/2026 13:30",
            ),
            OTHER.name,
            "other",
        ),
        pages(
            "pulmonary_note",
            LUNG,
            P,
            """**Visit date:** 10/08/2026   **Provider:** Evangeline Tran-Whitlow, MD   **Type:** New patient

## Reason for visit
High lung pressure found in the hospital, with mild COPD.

## History
Breathless for about a year, worse this summer, better since losing fluid. Dry cough at times. 25 pack-years, stopped in 1998. Worked
with fabric for 40 years. Never had a lung clot. No snoring that she knows of, lives alone.

## Examination
| BP | Pulse | SpO2 | Weight |
| 116/64 | 66, irregular | 93% RA, 90% walking | 150 lb |

Breath sounds reduced, no crackles. Loud second heart sound. Mild ankle swelling.

## Breathing tests today
| Test | Result | Percent of predicted |
| FEV1 | 1.52 L | 74% |
| FVC | 2.31 L | 86% |
| FEV1/FVC | 0.66 | |
| Diffusion (DLCO) | | 48% |

## Assessment and plan
**1. COPD, mild.** Does not explain the lung pressure by itself. Continue tiotropium.

**2. Pulmonary hypertension.** The catheterization numbers will decide the type. Awaiting that report. Scan for old clots ordered.

**3. Vaccines.** RSV and pneumonia vaccines up to date.

Return in 3 months.

Electronically signed by Evangeline Tran-Whitlow, MD, 10/08/2026 11:55""",
            title="PULMONARY CLINIC NOTE",
        ),
        labs(
            LAB,
            P,
            "10/19/2026 08:50",
            "B. Ostrowski, MD",
            {
                "Drug level": {"Digoxin": "2.4#level"},
                "Complete blood count": counts("11.4#anemia", "34.6", "81", "268"),
                "Basic metabolic panel": {
                    "Creatinine": "1.3",
                    "eGFR": "42",
                    "Sodium": "138",
                    "Potassium": "3.7",
                },
            },
            "{{level:Digoxin drawn 14 hours after the dose. Above the usual range. Suggest repeat in 1 week.}} Reported 10/19/2026 18:35.",
        ),
        unreadable(
            pages(
                "echo_report",
                HOSPITAL,
                P,
                """**Exam date:** 09/09/2026   **Ordered by:** C. Arkwright, MD

| Measurement | Result | Usual |
| LV ejection fraction | 60% | 54 to 74% |
| RV basal diameter | 4.9 cm | under 4.2 cm |
| RV systolic pressure | 68 mmHg | under 35 mmHg |
| Left atrium, volume index | 52 mL/m2 | under 35 mL/m2 |

## Impression
1. Normal left ventricular function.
2. Enlarged right ventricle with mildly reduced function.
3. Severe tricuspid regurgitation.
4. Severely raised pulmonary pressure.""",
                title="TRANSTHORACIC ECHOCARDIOGRAM",
            ),
            "echo",
        ),
        ecg(
            HOSPITAL,
            P,
            "09/08/2026 11:18",
            "104 bpm | n/a | 90 ms | 344 / 452 ms | 108 degrees",
            "Atrial fibrillation.\nRight axis deviation.\nPossible right ventricular hypertrophy.",
            "C. Arkwright, MD, 09/08/2026 14:00",
            damage="bad",
        ),
        pages(
            "home_nursing_note",
            HOME,
            P,
            """| Date | BP | Pulse | SpO2 | Weight | Swelling |
| 09/16 | 120/68 | 76 | 93% | 151 lb | to the shins |
| 09/19 | 118/66 | 72 | 94% | 151 lb | ankles |
| 09/23 | 122/70 | 74 | 93% | 150 lb | ankles |
| 09/26 | 116/64 | 70 | 94% | 150 lb | ankles |
| 09/30 | 118/66 | 68 | 93% | 150 lb | trace |
| 10/03 | 114/62 | 66 | 93% | 150 lb | trace |
| 10/07 | 116/64 | 64 | 94% | 150 lb | trace |

## Pill box check, 09/16/2026
Pill box filled by her niece from the bottles. {{digoxin:Digoxin bottle reads 0.25 mg, 1 tablet daily.}} All other bottles match the hospital sheet.
Called the office and left a message with the front desk.

## Home safety
Grab bars in the bath. Rugs taped. Phone by the bed. Meals on Wheels started.

## Plan
Last visit 10/07. Goals met. Call the agency for a gain of 3 lb in a day.

Signed: Octavia Renshaw, RN""",
            title="HOME NURSING VISIT RECORD",
        ),
        Borrowed(
            "preoperative_form",
            "tables/template_14_sample_5_tables",
            patient="Carlos M. Rivera",
            whole_page="stray",
        ),
        pages(
            "imaging_report",
            HOSPITAL,
            P,
            """**Exam date:** 09/08/2026   **Ordered by:** C. Arkwright, MD   **Exam:** CT angiography of the chest

## Findings
Pulmonary arteries: No clot down to the segmental level. Main pulmonary artery enlarged at 3.6 cm.
Heart: Right atrium and right ventricle enlarged. Small pericardial effusion. Contrast flows back into the liver veins.
Lungs: Mild emphysema in the upper lobes. Small right pleural effusion. No nodule or mass.
Lymph nodes: None enlarged.
Upper abdomen: Congested liver. Gallstones.
Bones: Old compression of T11.

## Impression
1. No pulmonary embolism.
2. Enlarged pulmonary artery and right heart, in keeping with pulmonary hypertension.
3. Mild emphysema. Small right pleural effusion.

Read by: Ambrose Kaminski, MD, 09/08/2026 15:44""",
            title="CT REPORT",
        ),
        vitals(
            HOSPITAL,
            P,
            "09/12/2026",
            "3 South",
            76,
            118,
            93,
            "Up to the chair for all meals. Legs raised. Walked 150 feet with the walker and therapy. Niece visited and took home the "
            "low-salt diet sheet.",
            rhythm="Atrial fib",
        ),
        mar(
            HOSPITAL,
            P,
            "09/12/2026",
            LIST_ALLERGY,
            """Digoxin | {{digoxin:0.125 mg by mouth}} | 09:02 G
            Torsemide | 20 mg by mouth | 09:02 G
            Metoprolol succinate | 50 mg by mouth | 09:02 G
            Rivaroxaban | 15 mg by mouth | 17:40 G
            Tiotropium | 2 puffs inhaled | 09:10 G
            Potassium chloride | 20 mEq by mouth | 09:02 G
            Acetaminophen | 650 mg by mouth | 22:15 G""",
            "{{dilt:Diltiazem discontinued 09/09/2026 by Dr. Arkwright.}}",
        ),
        labs(
            HOSPITAL,
            P,
            "09/13/2026 05:30",
            "C. Arkwright, MD",
            {
                "Complete blood count": counts("12.6#anemia", "38.2", "86", "244"),
                "Basic metabolic panel": {
                    "Glucose": "101",
                    "Urea nitrogen": "28",
                    "Creatinine": "1.3",
                    "eGFR": "42",
                    "Sodium": "138",
                    "Potassium": "4.0",
                    "Magnesium": "2.0",
                },
                "Cardiac": {"NT-proBNP": "2110"},
            },
        ),
        pages(
            "therapy_note",
            HOSPITAL,
            P,
            """**Date:** 09/12/2026   **Therapist:** Casimir Oyelaran, PT

## Before this illness
Walked with a cane indoors. One fall in 2025 without injury. Lives alone on the ground floor, no steps.

## Today
| Task | Level |
| Bed to sitting | Alone |
| Sitting to standing | Alone, uses arms |
| Walking | 150 feet with a wheeled walker, standby help |
| Oxygen while walking | 91% lowest |
| Timed Up and Go | 17 seconds |

## Assessment
Weaker than usual but safe with a walker. Some risk of falls.

## Plan
Home with a wheeled walker. Home exercise sheet given. Home nursing to check on safety. No further hospital therapy needed.

Electronically signed by Casimir Oyelaran, PT, 09/12/2026 15:05""",
            title="PHYSICAL THERAPY EVALUATION",
        ),
        consent(HOSPITAL, P, "Right heart catheterization", "Leopold Nakamura-Finch, MD", "09/11/2026"),
        pages(
            "office_note",
            CLINIC,
            P,
            """**Visit date:** 09/21/2026   **Provider:** Barnaby Ostrowski, MD   **Type:** Hospital follow-up

## Subjective
Home a week. Much lighter on her feet. Shoes fit again. Home nurse comes twice a week. No dizziness. Taking what is in the pill box.

## Objective
| BP | Pulse | Resp | SpO2 | Weight |
| 118/68 | 72, irregular | 16 | 93% RA | 150 lb |

Neck veins still up. Lungs clear. Swelling to the ankles only. Murmur at the lower left sternal edge.

## Assessment and plan
**1. Right heart failure.** Good response. Continue torsemide. Daily weights.

**2. Atrial fibrillation.** Rate good. Digoxin level next month.

**3. Kidney disease stage 3.** Recheck next month.

**4. Vaccines.** Flu vaccine given.

Return in 10 weeks.

Electronically signed by Barnaby Ostrowski, MD, 09/21/2026 10:37 AM""",
            title="OFFICE VISIT",
            damage="bad",
        ),
        duplicate(DISCHARGE, 1),
        face_sheet(
            CLINIC,
            P,
            "Apartment 1C, 77 Pier Street, Harrow Lake, MI 49999",
            "(555) 018-2144",
            "Medicare and Medicaid",
            "Galina Drosdov, niece, (555) 018-2145",
            DOCTOR,
        ),
        release(CLINIC, P, "Harbor Point Cardiology", "12/03/2026"),
    ),
    findings=(
        Finding(
            "digoxin",
            "conflict",
            "Digoxin was 0.125 mg daily at discharge, but the bottle and the office list say 0.25 mg daily, with no "
            "reason recorded.",
        ),
        Finding(
            "level",
            "open_followup",
            "The digoxin level was high at 2.4 on 10/19/2026, with a repeat advised in 1 week. No repeat is in the "
            "packet, and she now has nausea, yellowish vision and a pulse of 52.",
        ),
        Finding(
            "anemia",
            "trend",
            "Hemoglobin is falling on rivaroxaban: 12.6 (09/13/2026), 11.4 (10/19), 9.6 (12/03), with dark stools and "
            "no iron tablets to explain them.",
        ),
        Finding(
            "rhc",
            "missing_document",
            "The letter says the right heart catheterization report is attached, but it isn't.",
            missing="Right heart catheterization report, Harrow Lake Memorial Hospital, 09/11/2026",
        ),
        Finding("other", "misfiled_page", "An ECG belongs to another patient, Wilma Drozd, born 12/25/1941."),
        Finding(
            "stray", "misfiled_page", "A preoperative form belongs to another patient, Carlos M. Rivera."
        ),
        Finding("echo", "unreadable_page", "One page, after the 10/19/2026 labs, can't be read."),
    ),
    decoys=(
        Decoy(
            "dilt",
            "Diltiazem was stopped in the hospital.",
            "Stopped on purpose because it can worsen leg swelling.",
        ),
        Decoy(
            "loss",
            "Her weight has fallen by 25 lb since before the hospital stay.",
            "Intended fluid loss from the diuretic.",
        ),
    ),
)
