-- ============================================
-- Add new column
-- ============================================

ALTER TABLE question_bank

ADD COLUMN topic_tags TEXT[];



-- ============================================
-- Copy old data into array format
-- ============================================

UPDATE question_bank

SET topic_tags = ARRAY[topic_tag]

WHERE topic_tag IS NOT NULL;



-- ============================================
-- Drop old column
-- ============================================

ALTER TABLE question_bank

DROP COLUMN topic_tag;