"""
MediVoice AI - Medical Knowledge Base Seed Data

Contains evidence-grounded clinical guideline documents matching official
standards (ACC/AHA, ADA, ATA, WHO, CDC) to populate ChromaDB.
"""

from typing import List, Dict, Any

CLINICAL_KNOWLEDGE_DOCUMENTS: List[Dict[str, Any]] = [
    {
        "id": "hypertension_guidelines_2023",
        "title": "ACC/AHA Clinical Guidelines for High Blood Pressure in Adults",
        "source": "hypertension_guidelines_2023",
        "page": 1,
        "content": (
            "ACC/AHA Hypertension Diagnostic Criteria and Blood Pressure Categories: "
            "Normal Blood Pressure: Systolic less than 120 mmHg and diastolic less than 80 mmHg. "
            "Elevated Blood Pressure: Systolic 120-129 mmHg and diastolic less than 80 mmHg. "
            "Stage 1 Hypertension: Systolic 130-139 mmHg or diastolic 80-89 mmHg. "
            "Stage 2 Hypertension: Systolic 140 mmHg or higher, or diastolic 90 mmHg or higher. "
            "Hypertensive Crisis: Systolic over 180 mmHg and/or diastolic over 120 mmHg requiring prompt medical attention. "
            "Home blood pressure monitoring: Check twice daily (morning before medication, evening before dinner) seated quietly for 5 minutes."
        ),
    },
    {
        "id": "diabetes_management_v2",
        "title": "ADA Standards of Medical Care in Diabetes - Diagnostic Criteria",
        "source": "diabetes_management_v2",
        "page": 1,
        "content": (
            "American Diabetes Association (ADA) Diagnostic Criteria for Diabetes Mellitus: "
            "Normal Hemoglobin A1c (HbA1c): Below 5.7 percent. Normal fasting plasma glucose: 70 to 99 mg/dL. "
            "Pre-diabetes: HbA1c 5.7 percent to 6.4 percent, or impaired fasting glucose 100 to 125 mg/dL. "
            "Diabetes Mellitus: HbA1c 6.5 percent or higher on two separate tests, or fasting plasma glucose 126 mg/dL or higher. "
            "Oral Glucose Tolerance Test (OGTT): 2-hour plasma glucose 140-199 mg/dL indicates prediabetes; 200 mg/dL or higher indicates diabetes. "
            "Lifestyle interventions: 150 minutes per week of moderate physical activity and 5-7% weight reduction reduce diabetes progression risk by 58%."
        ),
    },
    {
        "id": "cbc_reference_standards",
        "title": "Complete Blood Count (CBC) Standard Reference Ranges & Interpretation",
        "source": "cbc_reference_standards",
        "page": 1,
        "content": (
            "Complete Blood Count (CBC) Adult Normal Reference Ranges: "
            "Hemoglobin (Hb): Adult males 13.8 to 17.2 g/dL; adult females 12.1 to 15.1 g/dL. Low hemoglobin indicates anemia; high indicates polycythemia. "
            "White Blood Cell Count (WBC): 4,000 to 11,000 cells per microliter (mcL). Elevated WBC (leukocytosis) suggests infection, inflammation, or stress; low WBC (leukopenia) suggests viral suppression or bone marrow issues. "
            "Platelets: 150,000 to 450,000 platelets per microliter. Low platelets (thrombocytopenia < 150k) carries bleeding risk; thrombocytosis (> 450k) indicates reactive or primary marrow condition. "
            "Red Blood Cell (RBC) count: Males 4.7 to 6.1 million/mcL, Females 4.2 to 5.4 million/mcL."
        ),
    },
    {
        "id": "lipid_profile_interpretation",
        "title": "NCEP ATP-III Clinical Guidelines for Lipid Panel Management",
        "source": "lipid_profile_interpretation",
        "page": 1,
        "content": (
            "Cardiovascular Lipid Profile Reference Standards and Optimal Targets: "
            "Total Cholesterol: Desirable below 200 mg/dL; Borderline high 200 to 239 mg/dL; High 240 mg/dL and above. "
            "Low-Density Lipoprotein (LDL) Cholesterol: Optimal less than 100 mg/dL; Near optimal 100-129 mg/dL; Borderline 130-159 mg/dL; High 160-189 mg/dL; Very high 190 mg/dL+. "
            "High-Density Lipoprotein (HDL) 'Good' Cholesterol: Protective 60 mg/dL or higher; Major risk factor if below 40 mg/dL in men or below 50 mg/dL in women. "
            "Triglycerides: Normal less than 150 mg/dL; Borderline 150-199 mg/dL; High 200-499 mg/dL; Very high 500 mg/dL+."
        ),
    },
    {
        "id": "thyroid_disorders_guide",
        "title": "American Thyroid Association (ATA) Hypothyroidism and TSH Guide",
        "source": "thyroid_disorders_guide",
        "page": 1,
        "content": (
            "Thyroid Function Tests & Hypothyroidism Clinical Guidance: "
            "Thyroid Stimulating Hormone (TSH) Normal Reference Range: 0.45 to 4.5 mIU/L (milli-international units per liter). "
            "Elevated TSH (> 4.5 mIU/L): Indicates primary hypothyroidism (underactive thyroid gland failing to produce adequate thyroid hormone T4). "
            "Clinical Symptoms of Hypothyroidism: Chronic fatigue, unexplained weight gain, cold intolerance, dry skin, constipation, bradycardia, muscle weakness, and depression. "
            "Suppressed TSH (< 0.4 mIU/L): Indicates hyperthyroidism (overactive thyroid), presenting with tachycardia, tremors, heat intolerance, and insomnia. "
            "Confirmatory testing: Free T4 (FT4) and Free T3 (FT3) levels."
        ),
    },
    {
        "id": "dengue_clinical_management",
        "title": "WHO Clinical Guidelines for Dengue Fever Diagnosis and Triage",
        "source": "dengue_clinical_management",
        "page": 1,
        "content": (
            "Dengue Fever Clinical Presentation and Warning Signs: "
            "Early Symptoms: Sudden onset high fever (up to 104 F / 40 C), severe retro-orbital eye pain, severe headaches, generalized muscle and joint pain ('breakbone fever'), nausea, and maculopapular rash. "
            "Critical Phase Warning Signs (Day 3-7): Severe continuous abdominal pain, persistent vomiting, mucosal bleeding (gums, nose), lethargy, and fluid accumulation. "
            "Management: Oral rehydration, paracetamol for fever. Avoid NSAIDs (aspirin, ibuprofen) due to bleeding risk. Monitor platelet count and hematocrit closely."
        ),
    },
    {
        "id": "medication_metformin_safety",
        "title": "Metformin Clinical Pharmacology & Adverse Effects Guide",
        "page": 102,
        "content": (
            "Metformin (biguanide antihyperglycemic) — Common Side Effects: Nausea, diarrhea, stomach discomfort, "
            "abdominal bloating/gas, metallic taste, and reduced appetite (often minimized by taking with meals or using extended-release). "
            "Serious Adverse Reactions: Rarely, metformin can cause lactic acidosis, a serious medical emergency. "
            "Seek urgent medical attention for unusual muscle pain, severe weakness, breathing difficulties, unusual drowsiness, or cold feeling. "
            "Safety Guidance: Do not stop or change prescribed metformin without consulting your doctor."
        ),
    },
    {
        "id": "medication_amlodipine_safety",
        "title": "Amlodipine Calcium Channel Blocker Safety Reference",
        "page": 118,
        "content": (
            "Amlodipine (dihydropyridine calcium channel blocker for hypertension/angina) — Common Side Effects: "
            "Ankle or lower-leg swelling (peripheral edema), headache, dizziness, facial flushing, fatigue, and palpitations. "
            "Serious Adverse Reactions: Seek medical attention for severe dizziness, fainting (syncope), chest pain worsening, "
            "or significant worsening swelling/shortness of breath. "
            "Safety Guidance: Do not stop or change prescribed amlodipine abruptly without consulting your doctor."
        ),
    },
    {
        "id": "medication_paracetamol_ibuprofen_safety",
        "title": "Analgesics & Antipyretics (Paracetamol & Ibuprofen) Safety Guide",
        "page": 84,
        "content": (
            "Paracetamol (Acetaminophen) — Common Side Effects: Generally well tolerated at therapeutic doses; mild nausea or rash occasionally. "
            "Serious Adverse Reactions: Exceeding maximum daily doses (typically 4,000 mg/day in adults) or combining with alcohol risks acute hepatotoxicity (liver injury). "
            "Ibuprofen (NSAID) — Common Side Effects: Stomach upset, heartburn, nausea. "
            "Serious Adverse Reactions: Gastrointestinal bleeding, stomach ulcers, kidney injury, or elevated blood pressure with prolonged/high-dose use. "
            "Safety Guidance: Consult a physician or pharmacist before taking if you have liver, kidney, or ulcer history."
        ),
    },
    {
        "id": "medication_antibiotics_safety",
        "title": "Antibiotic Stewardship & Safety (Amoxicillin & Azithromycin)",
        "page": 95,
        "content": (
            "Amoxicillin & Azithromycin — Common Side Effects: Mild diarrhea, nausea, stomach discomfort, or yeast infection. "
            "Serious Adverse Reactions: Seek urgent care for severe allergic reaction (hives, facial/throat swelling, wheezing) or severe watery/bloody diarrhea. "
            "Safety Guidance: Complete the full prescribed antibiotic course even if you feel better after a few days, unless your prescribing doctor instructs otherwise, to prevent relapse and antibiotic resistance."
        ),
    },
    {
        "id": "fatty_liver_masld_lifestyle",
        "title": "Fatty Liver (MASLD/NAFLD) & Cardiometabolic Lifestyle Guidelines",
        "page": 32,
        "content": (
            "Metabolic Dysfunction-Associated Steatotic Liver Disease (Fatty Liver) & Hypertension Lifestyle Management: "
            "1. Healthy Diet: Follow a DASH or Mediterranean-style eating pattern rich in vegetables, fruits, whole grains, legumes, "
            "lean proteins (fish, eggs, beans), and unsaturated fats (olive oil, nuts, seeds). Reduce sodium/salt (<1,500-2,300 mg/day) "
            "and avoid sugary drinks, sweets, refined carbohydrates, and ultra-processed foods. "
            "2. Regular Exercise: Aim for at least 150 minutes per week of moderate aerobic activity (brisk walking, cycling, swimming) "
            "plus muscle-strengthening exercises twice weekly. "
            "3. Weight Management: Gradual weight loss of 5-10% of body weight substantially reduces liver fat, inflammation, and blood pressure. "
            "4. Alcohol & Smoking: Avoid alcohol completely if you have fatty liver, and stop smoking to lower cardiovascular risk. "
            "5. Sleep & Stress: Target 7-9 hours of quality sleep nightly and practice stress-reduction techniques. "
            "6. Monitoring: Track home blood pressure regularly and monitor liver enzymes (ALT/AST), blood glucose, and lipids with your doctor."
        ),
    },
    {
        "id": "kidney_function_egfr_guidelines",
        "title": "KDIGO Kidney Function (Serum Creatinine & eGFR) Reference Guide",
        "source": "kidney_function_egfr_guidelines",
        "page": 1,
        "content": (
            "Kidney Function Reference Ranges: Serum Creatinine normal 0.6-1.2 mg/dL (adults); eGFR normal 90+ mL/min/1.73m2. "
            "eGFR 60-89 indicates mildly decreased filtration; eGFR 45-59 is CKD Stage 3a; eGFR 30-44 (e.g. eGFR 44) is CKD Stage 3b "
            "moderately-to-severely reduced kidney filtration requiring Nephrology / physician review, hydration assessment, and avoiding NSAIDs."
        ),
    },
    {
        "id": "vitamins_ferritin_deficiency_guide",
        "title": "Clinical Reference Ranges for Vitamin D, Vitamin B12, Ferritin & Uric Acid",
        "source": "vitamins_ferritin_deficiency_guide",
        "page": 1,
        "content": (
            "Micronutrient & Metabolic Reference Ranges: "
            "Vitamin D (25-OH): Sufficient 30-100 ng/mL; Insufficient 20-29 ng/mL; Deficient below 20 ng/mL. "
            "Vitamin B12: Normal 200-900 pg/mL; Deficient below 200 pg/mL (causes fatigue, neuropathy, megaloblastic anemia). "
            "Serum Ferritin (Iron Stores): Normal 30-300 ng/mL (men), 15-150 ng/mL (women); below 15-30 ng/mL indicates iron deficiency causing fatigue. "
            "Uric Acid: Normal 3.4-7.0 mg/dL (men), 2.4-6.0 mg/dL (women); elevated uric acid (>7.0 mg/dL) with big toe joint pain (podagra) points to gout."
        ),
    },
    {
        "id": "liver_inflammation_markers_guide",
        "title": "Hepatic Enzymes (ALT/SGPT, AST/SGOT) & Inflammatory Markers (ESR/CRP)",
        "source": "liver_inflammation_markers_guide",
        "page": 1,
        "content": (
            "Liver Function & Inflammatory Markers: "
            "ALT (SGPT): Normal 7-56 U/L; AST (SGOT): Normal 10-40 U/L. Mild-to-moderate elevations (e.g. ALT 92, AST 78) occur with fatty liver, medications, alcohol, or viral hepatitis. "
            "ESR (Erythrocyte Sedimentation Rate): Normal <20 mm/hr; CRP (C-Reactive Protein): Normal <5-10 mg/L. Elevated ESR and CRP indicate active systemic inflammation or infection."
        ),
    },
    {
        "id": "emergency_toxicology_rabies_obstetric",
        "title": "Emergency Triage: Poisoning, Animal Bites (Rabies PEP) & Obstetric Red Flags",
        "source": "emergency_toxicology_rabies_obstetric",
        "page": 1,
        "content": (
            "Emergency Protocols: "
            "1. Chemical/Bleach Ingestion or Drug Overdose: Call 112/108 or Poison Control immediately. Do NOT induce vomiting after bleach/caustic ingestion. "
            "2. Stray Dog Bite: Immediately wash the wound thoroughly with soap and running water for at least 15 minutes; do NOT apply turmeric or home pastes; go immediately to a hospital for Rabies Post-Exposure Prophylaxis (PEP) vaccine and immunoglobulin. "
            "3. Obstetric Emergency (e.g., 32 weeks pregnant with severe abdominal pain and heavy bleeding): Immediate emergency transfer (112/108) for placental abruption/preterm emergency. "
            "4. Mental Health / Self-Harm Crisis: Call 112/108 or Tele-MANAS (14416) / 988 Suicide & Crisis Lifeline immediately."
        ),
    },
]
