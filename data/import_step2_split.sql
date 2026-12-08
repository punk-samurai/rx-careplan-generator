-- Step 2: split the one big staging table into our 4 normalized tables.
--
-- Run this AFTER step 1 and after importing the CSV into staging_orders.
-- Everything is in one transaction: if any statement fails, nothing is written.

BEGIN;

-- Drop blank rows, in case the CSV import brought in empty lines.
DELETE FROM staging_orders WHERE coalesce(trim(order_id), '') = '';

-- 1. Patients: 80 rows in the sheet, but only one row per MRN.
--    DISTINCT ON (patient_mrn) keeps the first row for each MRN.
--    ON CONFLICT DO NOTHING skips MRNs that are already in the table.
INSERT INTO orders_patient (first_name, last_name, mrn, date_of_birth)
SELECT DISTINCT ON (patient_mrn)
       patient_first_name, patient_last_name, patient_mrn, patient_dob::date
FROM staging_orders
ORDER BY patient_mrn
ON CONFLICT (mrn) DO NOTHING;

-- 2. Providers: one row per NPI.
--    provider_phone / provider_fax are not in our model, so they're dropped.
INSERT INTO orders_provider (name, npi)
SELECT DISTINCT ON (provider_npi)
       provider_name, provider_npi
FROM staging_orders
ORDER BY provider_npi
ON CONFLICT (npi) DO NOTHING;

-- 3. Orders: one per sheet row. The JOINs turn MRN / NPI into the patient_id /
--    provider_id foreign keys - this is the moment "store the id, not the name"
--    actually happens.
--    We reuse the sheet's order_id (1000, 1001, ...) as our id so step 4 can
--    match each care plan to its order.
INSERT INTO orders_order (
    id, patient_id, provider_id, medication_name, primary_diagnosis,
    additional_diagnoses, medication_history, patient_records, created_at
)
SELECT
    s.order_id::bigint,
    p.id,
    pr.id,
    s.medication_name,
    s.primary_diagnosis_code,
    -- 'E11.9, I10' -> ["E11.9", "I10"] (same format the API stores)
    to_jsonb(regexp_split_to_array(trim(s.additional_diagnoses), '\s*,\s*')),
    to_jsonb(regexp_split_to_array(trim(s.medication_history), '\s*,\s*')),
    coalesce(s.patient_record, ''),
    -- Django fills created_at in Python, so the DB has no default for it.
    -- Use the real order date (9:00 UTC) so the same-day duplicate rule can be tested later.
    (s.order_date::date + time '09:00') AT TIME ZONE 'UTC'
FROM staging_orders s
JOIN orders_patient  p  ON p.mrn  = s.patient_mrn
JOIN orders_provider pr ON pr.npi = s.provider_npi;

-- 4. Care plans: one per order. The sheet already has the generated text,
--    so every plan is "completed".
INSERT INTO orders_careplan (order_id, status, content, created_at, updated_at)
SELECT o.id, 'completed', coalesce(s.care_plan_content, ''), o.created_at, o.created_at
FROM staging_orders s
JOIN orders_order o ON o.id = s.order_id::bigint;

-- 5. Move the id counter past the ids we inserted by hand.
--    The id column auto-increments from an internal counter (a "sequence").
--    We wrote ids 1000-1079 ourselves, so the counter doesn't know about them;
--    without this, the next order from the web form could get id 1000 again
--    and fail with "duplicate key".
SELECT setval(pg_get_serial_sequence('orders_order', 'id'), (SELECT max(id) FROM orders_order));

COMMIT;

-- 6. The staging table has done its job.
DROP TABLE staging_orders;

-- Check: expect 12 / 5 / 80 / 80
SELECT (SELECT count(*) FROM orders_patient)  AS patients,
       (SELECT count(*) FROM orders_provider) AS providers,
       (SELECT count(*) FROM orders_order)    AS orders,
       (SELECT count(*) FROM orders_careplan) AS care_plans;
