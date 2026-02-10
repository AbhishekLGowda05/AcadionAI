ALTER TABLE public.subjects
ADD COLUMN language_level integer;

COMMENT ON COLUMN public.subjects.language_level
IS '1 = first language, 2 = second, 3 = third; NULL for non-language subjects';

ALTER TABLE public.subjects
ADD CONSTRAINT ck_subjects_language_level
CHECK (language_level IN (1, 2, 3));
