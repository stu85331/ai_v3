BEGIN;
-- New tables only. Existing v1/v2, golden_dataset and demo are not changed.
CREATE TABLE IF NOT EXISTS public.golden_dataset_manufacturing (
 question_id text PRIMARY KEY,
 question text NOT NULL CHECK (btrim(question) <> ''),
 category text,
 expected_answer text,
 expected_action text,
 expected_source text,
 is_verity boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS public.qa_test_results_v3 (
 result_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_id text NOT NULL CHECK (project_id IN ('training','demo','manufacturing')),
 test_run_id text NOT NULL CHECK (btrim(test_run_id) <> ''),
 data_type text NOT NULL CHECK (data_type IN ('real','demo')),
 test_method text NOT NULL CHECK (test_method IN ('manual','imported')),
 question_id text NOT NULL,
 question text NOT NULL,
 category text,
 expected_answer text,
 expected_action text,
 expected_source text,
 reference_type text NOT NULL CHECK (reference_type IN ('verified','unverified','none')),
 verification_status text NOT NULL CHECK (verification_status IN ('verified','unverified','no_reference')),
 actual_answer text NOT NULL CHECK (btrim(actual_answer) <> ''),
 actual_source text,
 source_status text NOT NULL CHECK (source_status IN ('provided','missing','unknown')),
 actual_action text,
 response_time double precision CHECK (response_time >= 0),
 system_version text,
 tested_at timestamptz NOT NULL DEFAULT now(),
 timestamp_basis text NOT NULL CHECK (timestamp_basis IN ('recorded_at','source_timestamp')),
 recorded_by text NOT NULL,
 UNIQUE(project_id,test_run_id,test_method,question_id),
 CHECK ((project_id='demo' AND data_type='demo') OR (project_id<>'demo' AND data_type='real')),
 CHECK ((reference_type='verified' AND verification_status='verified') OR (reference_type='unverified' AND verification_status='unverified') OR (reference_type='none' AND verification_status='no_reference'))
);
CREATE TABLE IF NOT EXISTS public.qa_reviews_v3 (
 result_id uuid NOT NULL REFERENCES public.qa_test_results_v3(result_id),
 reviewer_id text NOT NULL,
 accuracy_score integer CHECK (accuracy_score IN (0,25,50,75,100)),
 citation_score integer CHECK (citation_score IN (0,25,50,75,100)),
 actual_action text NOT NULL CHECK (actual_action IN ('回答','補問','拒答','轉介','無法判定')),
 action_correct boolean,
 hallucination boolean,
 error_type text NOT NULL CHECK (error_type IN ('無','資訊遺漏','事實錯誤','無依據資訊','引用錯誤','處置錯誤','其他','無法判定')),
 reviewer_note text NOT NULL DEFAULT '',
 updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(result_id,reviewer_id)
);
ALTER TABLE public.golden_dataset_manufacturing ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.qa_test_results_v3 ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.qa_reviews_v3 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.golden_dataset_manufacturing, public.qa_test_results_v3, public.qa_reviews_v3 FROM PUBLIC, anon, authenticated;
REVOKE ALL ON public.golden_dataset_manufacturing, public.qa_test_results_v3, public.qa_reviews_v3 FROM service_role;
GRANT SELECT ON public.golden_dataset_manufacturing TO service_role;
GRANT SELECT, INSERT ON public.qa_test_results_v3 TO service_role;
GRANT SELECT, INSERT, UPDATE ON public.qa_reviews_v3 TO service_role;
COMMIT;
