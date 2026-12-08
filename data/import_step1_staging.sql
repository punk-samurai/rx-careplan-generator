-- Step 1: create a staging table that looks exactly like the spreadsheet.
--
-- Every column is TEXT on purpose: the staging table only has to accept the raw
-- CSV without complaining. Type conversion (text -> date, text -> json) happens
-- in step 2, where we control it.
--
-- After running this, import data/pharmacy_orders.csv into staging_orders
-- with TablePlus (right-click the table -> Import -> From CSV).

DROP TABLE IF EXISTS staging_orders;

CREATE TABLE staging_orders (
    order_id                  TEXT,
    patient_first_name        TEXT,
    patient_last_name         TEXT,
    patient_mrn               TEXT,
    patient_dob               TEXT,
    patient_sex               TEXT,
    patient_weight            TEXT,
    patient_allergies         TEXT,
    provider_name             TEXT,
    provider_npi              TEXT,
    provider_phone            TEXT,
    provider_fax              TEXT,
    medication_name           TEXT,
    primary_diagnosis_code    TEXT,
    primary_diagnosis_desc    TEXT,
    additional_diagnoses      TEXT,
    additional_diagnoses_desc TEXT,
    medication_history        TEXT,
    order_date                TEXT,
    patient_record            TEXT,
    care_plan_content         TEXT
);
