drop extension if exists "pg_net";

alter table "public"."admission_leads" drop constraint "admission_leads_source_check";

alter table "public"."admission_leads" drop constraint "admission_leads_status_check";

alter table "public"."announcements" drop constraint "announcements_approval_status_check";

alter table "public"."announcements" drop constraint "announcements_target_audience_check";

alter table "public"."baseline_assessment_scores" drop constraint "baseline_assessment_scores_proficiency_level_check";

alter table "public"."biometric_devices" drop constraint "biometric_devices_status_check";

alter table "public"."biometric_logs" drop constraint "biometric_logs_direction_check";

alter table "public"."campaign_recipients" drop constraint "campaign_recipients_recipient_type_check";

alter table "public"."campaign_recipients" drop constraint "campaign_recipients_status_check";

alter table "public"."club_activity_participation" drop constraint "club_activity_participation_attendance_status_check";

alter table "public"."club_activity_schedule" drop constraint "club_activity_schedule_status_check";

alter table "public"."club_memberships" drop constraint "club_memberships_status_check";

alter table "public"."club_position_holders" drop constraint "club_position_holders_status_check";

alter table "public"."co_scholastic_areas" drop constraint "co_scholastic_areas_area_type_check";

alter table "public"."communication_approvals" drop constraint "communication_approvals_communication_type_check";

alter table "public"."communication_approvals" drop constraint "communication_approvals_status_check";

alter table "public"."communication_campaigns" drop constraint "communication_campaigns_channel_check";

alter table "public"."communication_campaigns" drop constraint "communication_campaigns_status_check";

alter table "public"."discounts" drop constraint "discounts_type_check";

alter table "public"."enquiry_follow_ups" drop constraint "enquiry_follow_ups_interaction_type_check";

alter table "public"."grading_scales" drop constraint "grading_scales_scale_type_check";

alter table "public"."inventory_damaged_items" drop constraint "inventory_damaged_items_damage_type_check";

alter table "public"."inventory_issues" drop constraint "inventory_issues_issued_to_type_check";

alter table "public"."inventory_issues" drop constraint "inventory_issues_status_check";

alter table "public"."inventory_stock_transfers" drop constraint "inventory_stock_transfers_status_check";

alter table "public"."invoices" drop constraint "invoices_status_check";

alter table "public"."issues" drop constraint "issues_priority_check";

alter table "public"."issues" drop constraint "issues_status_check";

alter table "public"."job_applications" drop constraint "job_applications_status_check";

alter table "public"."job_postings" drop constraint "job_postings_status_check";

alter table "public"."library_book_copies" drop constraint "library_book_copies_status_check";

alter table "public"."library_book_reservations" drop constraint "library_book_reservations_status_check";

alter table "public"."library_digital_resources" drop constraint "library_digital_resources_access_type_check";

alter table "public"."library_digital_resources" drop constraint "library_digital_resources_resource_type_check";

alter table "public"."library_transactions" drop constraint "library_transactions_status_check";

alter table "public"."lms_assessment_attempts" drop constraint "lms_assessment_attempts_status_check";

alter table "public"."lms_assessment_questions" drop constraint "lms_assessment_questions_question_type_check";

alter table "public"."lms_assignment_submissions" drop constraint "lms_assignment_submissions_status_check";

alter table "public"."lms_assignments" drop constraint "lms_assignments_assignment_type_check";

alter table "public"."lms_assignments" drop constraint "lms_assignments_submission_type_check";

alter table "public"."marks" drop constraint "marks_entry_mode_check";

alter table "public"."payment_reconciliation" drop constraint "payment_reconciliation_status_check";

alter table "public"."payments" drop constraint "payments_status_check";

alter table "public"."payroll_components" drop constraint "payroll_components_type_check";

alter table "public"."payroll_entries" drop constraint "payroll_entries_payment_status_check";

alter table "public"."payroll_runs" drop constraint "payroll_runs_status_check";

alter table "public"."pre_admission_exams" drop constraint "pre_admission_exams_status_check";

alter table "public"."pre_admission_registrations" drop constraint "pre_admission_registrations_result_status_check";

alter table "public"."profiles" drop constraint "chk_gender";

alter table "public"."purchase_orders" drop constraint "purchase_orders_status_check";

alter table "public"."purchase_requisitions" drop constraint "purchase_requisitions_status_check";

alter table "public"."purchase_rfqs" drop constraint "purchase_rfqs_status_check";

alter table "public"."question_bank" drop constraint "question_bank_complexity_level_check";

alter table "public"."roles_definition" drop constraint "chk_valid_role";

alter table "public"."school_modules" drop constraint "chk_plan";

alter table "public"."service_api_keys" drop constraint "chk_key_type";

alter table "public"."staff_attendance" drop constraint "staff_attendance_attendance_mode_check";

alter table "public"."staff_attendance" drop constraint "staff_attendance_status_check";

alter table "public"."staff_feedback" drop constraint "staff_feedback_feedback_type_check";

alter table "public"."staff_inventory_assignments" drop constraint "staff_inventory_assignments_status_check";

alter table "public"."staff_leaves" drop constraint "staff_leaves_status_check";

alter table "public"."staff_professional_development" drop constraint "staff_professional_development_activity_type_check";

alter table "public"."staff_professional_development" drop constraint "staff_professional_development_status_check";

alter table "public"."staff_tasks" drop constraint "staff_tasks_priority_check";

alter table "public"."staff_tasks" drop constraint "staff_tasks_status_check";

alter table "public"."staff_wall_posts" drop constraint "staff_wall_posts_post_type_check";

alter table "public"."staff_wall_posts" drop constraint "staff_wall_posts_visibility_check";

alter table "public"."store_orders" drop constraint "store_orders_delivery_status_check";

alter table "public"."store_orders" drop constraint "store_orders_payment_status_check";

alter table "public"."store_size_groups" drop constraint "store_size_groups_size_type_check";

alter table "public"."student_contacts" drop constraint "chk_relationship";

alter table "public"."student_diary_entries" drop constraint "student_diary_entries_type_check";

alter table "public"."student_documents" drop constraint "chk_document_type";

alter table "public"."student_skill_assessments" drop constraint "student_skill_assessments_proficiency_level_check";

alter table "public"."student_transport_assignments" drop constraint "student_transport_assignments_transport_mode_check";

alter table "public"."syllabus_coverage" drop constraint "syllabus_coverage_status_check";

alter table "public"."tc_requests" drop constraint "tc_requests_reason_for_leaving_check";

alter table "public"."tc_requests" drop constraint "tc_requests_status_check";

alter table "public"."teaching_plans" drop constraint "teaching_plans_status_check";

alter table "public"."teaching_plans" drop constraint "teaching_plans_supervisor_review_status_check";

alter table "public"."transport_daily_reports" drop constraint "transport_daily_reports_trip_type_check";

alter table "public"."transport_vehicle_documents" drop constraint "transport_vehicle_documents_document_type_check";

alter table "public"."transport_vehicle_maintenance" drop constraint "transport_vehicle_maintenance_maintenance_type_check";

alter table "public"."transport_vehicle_maintenance" drop constraint "transport_vehicle_maintenance_status_check";

alter table "public"."admission_leads" add constraint "admission_leads_source_check" CHECK (((source)::text = ANY ((ARRAY['website'::character varying, 'walk_in'::character varying, 'referral'::character varying, 'social_media'::character varying])::text[]))) not valid;

alter table "public"."admission_leads" validate constraint "admission_leads_source_check";

alter table "public"."admission_leads" add constraint "admission_leads_status_check" CHECK (((status)::text = ANY ((ARRAY['new'::character varying, 'contacted'::character varying, 'visited'::character varying, 'exam_scheduled'::character varying, 'admitted'::character varying, 'lost'::character varying])::text[]))) not valid;

alter table "public"."admission_leads" validate constraint "admission_leads_status_check";

alter table "public"."announcements" add constraint "announcements_approval_status_check" CHECK (((approval_status)::text = ANY ((ARRAY['draft'::character varying, 'pending'::character varying, 'approved'::character varying, 'rejected'::character varying, 'published'::character varying])::text[]))) not valid;

alter table "public"."announcements" validate constraint "announcements_approval_status_check";

alter table "public"."announcements" add constraint "announcements_target_audience_check" CHECK (((target_audience)::text = ANY ((ARRAY['all'::character varying, 'students'::character varying, 'parents'::character varying, 'teachers'::character varying, 'staff'::character varying])::text[]))) not valid;

alter table "public"."announcements" validate constraint "announcements_target_audience_check";

alter table "public"."baseline_assessment_scores" add constraint "baseline_assessment_scores_proficiency_level_check" CHECK (((proficiency_level)::text = ANY ((ARRAY['below'::character varying, 'basic'::character varying, 'proficient'::character varying, 'advanced'::character varying])::text[]))) not valid;

alter table "public"."baseline_assessment_scores" validate constraint "baseline_assessment_scores_proficiency_level_check";

alter table "public"."biometric_devices" add constraint "biometric_devices_status_check" CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'offline'::character varying, 'maintenance'::character varying])::text[]))) not valid;

alter table "public"."biometric_devices" validate constraint "biometric_devices_status_check";

alter table "public"."biometric_logs" add constraint "biometric_logs_direction_check" CHECK (((direction)::text = ANY ((ARRAY['in'::character varying, 'out'::character varying, 'auto'::character varying])::text[]))) not valid;

alter table "public"."biometric_logs" validate constraint "biometric_logs_direction_check";

alter table "public"."campaign_recipients" add constraint "campaign_recipients_recipient_type_check" CHECK (((recipient_type)::text = ANY ((ARRAY['parent'::character varying, 'student'::character varying, 'teacher'::character varying, 'staff'::character varying])::text[]))) not valid;

alter table "public"."campaign_recipients" validate constraint "campaign_recipients_recipient_type_check";

alter table "public"."campaign_recipients" add constraint "campaign_recipients_status_check" CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'sent'::character varying, 'delivered'::character varying, 'failed'::character varying, 'bounced'::character varying])::text[]))) not valid;

alter table "public"."campaign_recipients" validate constraint "campaign_recipients_status_check";

alter table "public"."club_activity_participation" add constraint "club_activity_participation_attendance_status_check" CHECK (((attendance_status)::text = ANY ((ARRAY['present'::character varying, 'absent'::character varying, 'late'::character varying, 'excused'::character varying])::text[]))) not valid;

alter table "public"."club_activity_participation" validate constraint "club_activity_participation_attendance_status_check";

alter table "public"."club_activity_schedule" add constraint "club_activity_schedule_status_check" CHECK (((status)::text = ANY ((ARRAY['scheduled'::character varying, 'ongoing'::character varying, 'completed'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."club_activity_schedule" validate constraint "club_activity_schedule_status_check";

alter table "public"."club_memberships" add constraint "club_memberships_status_check" CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'inactive'::character varying, 'removed'::character varying])::text[]))) not valid;

alter table "public"."club_memberships" validate constraint "club_memberships_status_check";

alter table "public"."club_position_holders" add constraint "club_position_holders_status_check" CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'resigned'::character varying, 'term_ended'::character varying, 'removed'::character varying])::text[]))) not valid;

alter table "public"."club_position_holders" validate constraint "club_position_holders_status_check";

alter table "public"."co_scholastic_areas" add constraint "co_scholastic_areas_area_type_check" CHECK (((area_type)::text = ANY ((ARRAY['activity'::character varying, 'skill'::character varying, 'behavior'::character varying])::text[]))) not valid;

alter table "public"."co_scholastic_areas" validate constraint "co_scholastic_areas_area_type_check";

alter table "public"."communication_approvals" add constraint "communication_approvals_communication_type_check" CHECK (((communication_type)::text = ANY ((ARRAY['announcement'::character varying, 'campaign'::character varying, 'voice'::character varying, 'diary'::character varying])::text[]))) not valid;

alter table "public"."communication_approvals" validate constraint "communication_approvals_communication_type_check";

alter table "public"."communication_approvals" add constraint "communication_approvals_status_check" CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying, 'escalated'::character varying])::text[]))) not valid;

alter table "public"."communication_approvals" validate constraint "communication_approvals_status_check";

alter table "public"."communication_campaigns" add constraint "communication_campaigns_channel_check" CHECK (((channel)::text = ANY ((ARRAY['sms'::character varying, 'email'::character varying, 'whatsapp'::character varying, 'push'::character varying])::text[]))) not valid;

alter table "public"."communication_campaigns" validate constraint "communication_campaigns_channel_check";

alter table "public"."communication_campaigns" add constraint "communication_campaigns_status_check" CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'scheduled'::character varying, 'processing'::character varying, 'completed'::character varying, 'failed'::character varying])::text[]))) not valid;

alter table "public"."communication_campaigns" validate constraint "communication_campaigns_status_check";

alter table "public"."discounts" add constraint "discounts_type_check" CHECK (((type)::text = ANY ((ARRAY['percentage'::character varying, 'flat'::character varying])::text[]))) not valid;

alter table "public"."discounts" validate constraint "discounts_type_check";

alter table "public"."enquiry_follow_ups" add constraint "enquiry_follow_ups_interaction_type_check" CHECK (((interaction_type)::text = ANY ((ARRAY['call'::character varying, 'email'::character varying, 'meeting'::character varying, 'whatsapp'::character varying])::text[]))) not valid;

alter table "public"."enquiry_follow_ups" validate constraint "enquiry_follow_ups_interaction_type_check";

alter table "public"."grading_scales" add constraint "grading_scales_scale_type_check" CHECK (((scale_type)::text = ANY ((ARRAY['percentage'::character varying, 'gpa'::character varying, 'letter'::character varying, 'custom'::character varying])::text[]))) not valid;

alter table "public"."grading_scales" validate constraint "grading_scales_scale_type_check";

alter table "public"."inventory_damaged_items" add constraint "inventory_damaged_items_damage_type_check" CHECK (((damage_type)::text = ANY ((ARRAY['broken'::character varying, 'expired'::character varying, 'lost'::character varying, 'stolen'::character varying, 'other'::character varying])::text[]))) not valid;

alter table "public"."inventory_damaged_items" validate constraint "inventory_damaged_items_damage_type_check";

alter table "public"."inventory_issues" add constraint "inventory_issues_issued_to_type_check" CHECK (((issued_to_type)::text = ANY ((ARRAY['student'::character varying, 'teacher'::character varying, 'department'::character varying])::text[]))) not valid;

alter table "public"."inventory_issues" validate constraint "inventory_issues_issued_to_type_check";

alter table "public"."inventory_issues" add constraint "inventory_issues_status_check" CHECK (((status)::text = ANY ((ARRAY['issued'::character varying, 'returned'::character varying, 'lost'::character varying])::text[]))) not valid;

alter table "public"."inventory_issues" validate constraint "inventory_issues_status_check";

alter table "public"."inventory_stock_transfers" add constraint "inventory_stock_transfers_status_check" CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'completed'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."inventory_stock_transfers" validate constraint "inventory_stock_transfers_status_check";

alter table "public"."invoices" add constraint "invoices_status_check" CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'issued'::character varying, 'paid'::character varying, 'partial'::character varying, 'overdue'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."invoices" validate constraint "invoices_status_check";

alter table "public"."issues" add constraint "issues_priority_check" CHECK (((priority)::text = ANY ((ARRAY['low'::character varying, 'medium'::character varying, 'high'::character varying, 'critical'::character varying])::text[]))) not valid;

alter table "public"."issues" validate constraint "issues_priority_check";

alter table "public"."issues" add constraint "issues_status_check" CHECK (((status)::text = ANY ((ARRAY['open'::character varying, 'in_progress'::character varying, 'resolved'::character varying, 'closed'::character varying, 'reopened'::character varying])::text[]))) not valid;

alter table "public"."issues" validate constraint "issues_status_check";

alter table "public"."job_applications" add constraint "job_applications_status_check" CHECK (((status)::text = ANY ((ARRAY['applied'::character varying, 'screening'::character varying, 'interview'::character varying, 'offered'::character varying, 'rejected'::character varying, 'hired'::character varying])::text[]))) not valid;

alter table "public"."job_applications" validate constraint "job_applications_status_check";

alter table "public"."job_postings" add constraint "job_postings_status_check" CHECK (((status)::text = ANY ((ARRAY['open'::character varying, 'closed'::character varying, 'hold'::character varying])::text[]))) not valid;

alter table "public"."job_postings" validate constraint "job_postings_status_check";

alter table "public"."library_book_copies" add constraint "library_book_copies_status_check" CHECK (((status)::text = ANY ((ARRAY['available'::character varying, 'issued'::character varying, 'lost'::character varying, 'damaged'::character varying, 'maintenance'::character varying])::text[]))) not valid;

alter table "public"."library_book_copies" validate constraint "library_book_copies_status_check";

alter table "public"."library_book_reservations" add constraint "library_book_reservations_status_check" CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'fulfilled'::character varying, 'expired'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."library_book_reservations" validate constraint "library_book_reservations_status_check";

alter table "public"."library_digital_resources" add constraint "library_digital_resources_access_type_check" CHECK (((access_type)::text = ANY ((ARRAY['free'::character varying, 'subscription'::character varying, 'purchased'::character varying])::text[]))) not valid;

alter table "public"."library_digital_resources" validate constraint "library_digital_resources_access_type_check";

alter table "public"."library_digital_resources" add constraint "library_digital_resources_resource_type_check" CHECK (((resource_type)::text = ANY ((ARRAY['ebook'::character varying, 'journal'::character varying, 'video'::character varying, 'audio'::character varying, 'article'::character varying])::text[]))) not valid;

alter table "public"."library_digital_resources" validate constraint "library_digital_resources_resource_type_check";

alter table "public"."library_transactions" add constraint "library_transactions_status_check" CHECK (((status)::text = ANY ((ARRAY['issued'::character varying, 'returned'::character varying, 'overdue'::character varying, 'lost'::character varying])::text[]))) not valid;

alter table "public"."library_transactions" validate constraint "library_transactions_status_check";

alter table "public"."lms_assessment_attempts" add constraint "lms_assessment_attempts_status_check" CHECK (((status)::text = ANY ((ARRAY['in_progress'::character varying, 'submitted'::character varying, 'evaluated'::character varying])::text[]))) not valid;

alter table "public"."lms_assessment_attempts" validate constraint "lms_assessment_attempts_status_check";

alter table "public"."lms_assessment_questions" add constraint "lms_assessment_questions_question_type_check" CHECK (((question_type)::text = ANY ((ARRAY['mcq'::character varying, 'true_false'::character varying, 'short_answer'::character varying])::text[]))) not valid;

alter table "public"."lms_assessment_questions" validate constraint "lms_assessment_questions_question_type_check";

alter table "public"."lms_assignment_submissions" add constraint "lms_assignment_submissions_status_check" CHECK (((status)::text = ANY ((ARRAY['submitted'::character varying, 'evaluated'::character varying, 'returned'::character varying])::text[]))) not valid;

alter table "public"."lms_assignment_submissions" validate constraint "lms_assignment_submissions_status_check";

alter table "public"."lms_assignments" add constraint "lms_assignments_assignment_type_check" CHECK (((assignment_type)::text = ANY ((ARRAY['homework'::character varying, 'project'::character varying, 'research'::character varying, 'presentation'::character varying])::text[]))) not valid;

alter table "public"."lms_assignments" validate constraint "lms_assignments_assignment_type_check";

alter table "public"."lms_assignments" add constraint "lms_assignments_submission_type_check" CHECK (((submission_type)::text = ANY ((ARRAY['online'::character varying, 'offline'::character varying, 'both'::character varying])::text[]))) not valid;

alter table "public"."lms_assignments" validate constraint "lms_assignments_submission_type_check";

alter table "public"."marks" add constraint "marks_entry_mode_check" CHECK (((entry_mode)::text = ANY ((ARRAY['manual'::character varying, 'bulk_upload'::character varying, 'objective_exam'::character varying])::text[]))) not valid;

alter table "public"."marks" validate constraint "marks_entry_mode_check";

alter table "public"."payment_reconciliation" add constraint "payment_reconciliation_status_check" CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'in_progress'::character varying, 'completed'::character varying, 'discrepancy'::character varying])::text[]))) not valid;

alter table "public"."payment_reconciliation" validate constraint "payment_reconciliation_status_check";

alter table "public"."payments" add constraint "payments_status_check" CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'completed'::character varying, 'failed'::character varying, 'refunded'::character varying])::text[]))) not valid;

alter table "public"."payments" validate constraint "payments_status_check";

alter table "public"."payroll_components" add constraint "payroll_components_type_check" CHECK (((type)::text = ANY ((ARRAY['earning'::character varying, 'deduction'::character varying])::text[]))) not valid;

alter table "public"."payroll_components" validate constraint "payroll_components_type_check";

alter table "public"."payroll_entries" add constraint "payroll_entries_payment_status_check" CHECK (((payment_status)::text = ANY ((ARRAY['pending'::character varying, 'paid'::character varying, 'failed'::character varying])::text[]))) not valid;

alter table "public"."payroll_entries" validate constraint "payroll_entries_payment_status_check";

alter table "public"."payroll_runs" add constraint "payroll_runs_status_check" CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'processing'::character varying, 'completed'::character varying, 'paid'::character varying])::text[]))) not valid;

alter table "public"."payroll_runs" validate constraint "payroll_runs_status_check";

alter table "public"."pre_admission_exams" add constraint "pre_admission_exams_status_check" CHECK (((status)::text = ANY ((ARRAY['scheduled'::character varying, 'completed'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."pre_admission_exams" validate constraint "pre_admission_exams_status_check";

alter table "public"."pre_admission_registrations" add constraint "pre_admission_registrations_result_status_check" CHECK (((result_status)::text = ANY ((ARRAY['pending'::character varying, 'pass'::character varying, 'fail'::character varying])::text[]))) not valid;

alter table "public"."pre_admission_registrations" validate constraint "pre_admission_registrations_result_status_check";

alter table "public"."profiles" add constraint "chk_gender" CHECK (((gender IS NULL) OR ((gender)::text = ANY ((ARRAY['Male'::character varying, 'Female'::character varying, 'Other'::character varying, 'Prefer not to say'::character varying])::text[])))) not valid;

alter table "public"."profiles" validate constraint "chk_gender";

alter table "public"."purchase_orders" add constraint "purchase_orders_status_check" CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'sent'::character varying, 'partial'::character varying, 'received'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."purchase_orders" validate constraint "purchase_orders_status_check";

alter table "public"."purchase_requisitions" add constraint "purchase_requisitions_status_check" CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'pending'::character varying, 'approved'::character varying, 'rejected'::character varying, 'ordered'::character varying])::text[]))) not valid;

alter table "public"."purchase_requisitions" validate constraint "purchase_requisitions_status_check";

alter table "public"."purchase_rfqs" add constraint "purchase_rfqs_status_check" CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'sent'::character varying, 'closed'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."purchase_rfqs" validate constraint "purchase_rfqs_status_check";

alter table "public"."question_bank" add constraint "question_bank_complexity_level_check" CHECK (((complexity_level)::text = ANY ((ARRAY['easy'::character varying, 'medium'::character varying, 'hard'::character varying])::text[]))) not valid;

alter table "public"."question_bank" validate constraint "question_bank_complexity_level_check";

alter table "public"."roles_definition" add constraint "chk_valid_role" CHECK (((role_name)::text = ANY ((ARRAY['super_admin'::character varying, 'admin'::character varying, 'teacher'::character varying, 'parent'::character varying, 'student'::character varying, 'front_office'::character varying, 'accountant'::character varying, 'librarian'::character varying, 'transport_admin'::character varying])::text[]))) not valid;

alter table "public"."roles_definition" validate constraint "chk_valid_role";

alter table "public"."school_modules" add constraint "chk_plan" CHECK (((plan)::text = ANY ((ARRAY['basic'::character varying, 'pro'::character varying, 'enterprise'::character varying, 'trial'::character varying, 'custom'::character varying])::text[]))) not valid;

alter table "public"."school_modules" validate constraint "chk_plan";

alter table "public"."service_api_keys" add constraint "chk_key_type" CHECK (((key_type)::text = ANY ((ARRAY['openrouter'::character varying, 'openai'::character varying, 'anthropic'::character varying, 'razorpay'::character varying, 'sms_gateway'::character varying, 'whatsapp'::character varying, 'internal_agent'::character varying, 'hmac_signing'::character varying])::text[]))) not valid;

alter table "public"."service_api_keys" validate constraint "chk_key_type";

alter table "public"."staff_attendance" add constraint "staff_attendance_attendance_mode_check" CHECK (((attendance_mode)::text = ANY ((ARRAY['manual'::character varying, 'biometric'::character varying, 'app'::character varying, 'web'::character varying])::text[]))) not valid;

alter table "public"."staff_attendance" validate constraint "staff_attendance_attendance_mode_check";

alter table "public"."staff_attendance" add constraint "staff_attendance_status_check" CHECK (((status)::text = ANY ((ARRAY['present'::character varying, 'absent'::character varying, 'half_day'::character varying, 'on_leave'::character varying, 'holiday'::character varying])::text[]))) not valid;

alter table "public"."staff_attendance" validate constraint "staff_attendance_status_check";

alter table "public"."staff_feedback" add constraint "staff_feedback_feedback_type_check" CHECK (((feedback_type)::text = ANY ((ARRAY['self'::character varying, 'peer'::character varying, 'supervisor'::character varying, 'subordinate'::character varying])::text[]))) not valid;

alter table "public"."staff_feedback" validate constraint "staff_feedback_feedback_type_check";

alter table "public"."staff_inventory_assignments" add constraint "staff_inventory_assignments_status_check" CHECK (((status)::text = ANY ((ARRAY['assigned'::character varying, 'returned'::character varying, 'lost'::character varying])::text[]))) not valid;

alter table "public"."staff_inventory_assignments" validate constraint "staff_inventory_assignments_status_check";

alter table "public"."staff_leaves" add constraint "staff_leaves_status_check" CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying])::text[]))) not valid;

alter table "public"."staff_leaves" validate constraint "staff_leaves_status_check";

alter table "public"."staff_professional_development" add constraint "staff_professional_development_activity_type_check" CHECK (((activity_type)::text = ANY ((ARRAY['workshop'::character varying, 'seminar'::character varying, 'certification'::character varying, 'course'::character varying])::text[]))) not valid;

alter table "public"."staff_professional_development" validate constraint "staff_professional_development_activity_type_check";

alter table "public"."staff_professional_development" add constraint "staff_professional_development_status_check" CHECK (((status)::text = ANY ((ARRAY['planned'::character varying, 'ongoing'::character varying, 'completed'::character varying])::text[]))) not valid;

alter table "public"."staff_professional_development" validate constraint "staff_professional_development_status_check";

alter table "public"."staff_tasks" add constraint "staff_tasks_priority_check" CHECK (((priority)::text = ANY ((ARRAY['low'::character varying, 'medium'::character varying, 'high'::character varying, 'urgent'::character varying])::text[]))) not valid;

alter table "public"."staff_tasks" validate constraint "staff_tasks_priority_check";

alter table "public"."staff_tasks" add constraint "staff_tasks_status_check" CHECK (((status)::text = ANY ((ARRAY['assigned'::character varying, 'in_progress'::character varying, 'completed'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."staff_tasks" validate constraint "staff_tasks_status_check";

alter table "public"."staff_wall_posts" add constraint "staff_wall_posts_post_type_check" CHECK (((post_type)::text = ANY ((ARRAY['announcement'::character varying, 'update'::character varying, 'achievement'::character varying, 'question'::character varying])::text[]))) not valid;

alter table "public"."staff_wall_posts" validate constraint "staff_wall_posts_post_type_check";

alter table "public"."staff_wall_posts" add constraint "staff_wall_posts_visibility_check" CHECK (((visibility)::text = ANY ((ARRAY['all'::character varying, 'teachers'::character varying, 'admins'::character varying, 'department'::character varying])::text[]))) not valid;

alter table "public"."staff_wall_posts" validate constraint "staff_wall_posts_visibility_check";

alter table "public"."store_orders" add constraint "store_orders_delivery_status_check" CHECK (((delivery_status)::text = ANY ((ARRAY['processing'::character varying, 'ready_for_pickup'::character varying, 'delivered'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."store_orders" validate constraint "store_orders_delivery_status_check";

alter table "public"."store_orders" add constraint "store_orders_payment_status_check" CHECK (((payment_status)::text = ANY ((ARRAY['pending'::character varying, 'paid'::character varying, 'failed'::character varying])::text[]))) not valid;

alter table "public"."store_orders" validate constraint "store_orders_payment_status_check";

alter table "public"."store_size_groups" add constraint "store_size_groups_size_type_check" CHECK (((size_type)::text = ANY ((ARRAY['shirt'::character varying, 'trouser'::character varying, 'shoe'::character varying, 'skirt'::character varying])::text[]))) not valid;

alter table "public"."store_size_groups" validate constraint "store_size_groups_size_type_check";

alter table "public"."student_contacts" add constraint "chk_relationship" CHECK (((relationship_type)::text = ANY ((ARRAY['Father'::character varying, 'Mother'::character varying, 'Guardian'::character varying, 'Grandfather'::character varying, 'Grandmother'::character varying, 'Uncle'::character varying, 'Aunt'::character varying, 'Sibling'::character varying, 'Other'::character varying])::text[]))) not valid;

alter table "public"."student_contacts" validate constraint "chk_relationship";

alter table "public"."student_diary_entries" add constraint "student_diary_entries_type_check" CHECK (((type)::text = ANY ((ARRAY['remark'::character varying, 'complaint'::character varying, 'appreciation'::character varying, 'homework_status'::character varying])::text[]))) not valid;

alter table "public"."student_diary_entries" validate constraint "student_diary_entries_type_check";

alter table "public"."student_documents" add constraint "chk_document_type" CHECK (((document_type)::text = ANY ((ARRAY['aadhaar'::character varying, 'birth_certificate'::character varying, 'transfer_certificate'::character varying, 'marksheet'::character varying, 'photo'::character varying, 'medical_certificate'::character varying, 'income_certificate'::character varying, 'caste_certificate'::character varying, 'residence_proof'::character varying, 'other'::character varying])::text[]))) not valid;

alter table "public"."student_documents" validate constraint "chk_document_type";

alter table "public"."student_skill_assessments" add constraint "student_skill_assessments_proficiency_level_check" CHECK (((proficiency_level)::text = ANY ((ARRAY['excellent'::character varying, 'good'::character varying, 'satisfactory'::character varying, 'needs_improvement'::character varying])::text[]))) not valid;

alter table "public"."student_skill_assessments" validate constraint "student_skill_assessments_proficiency_level_check";

alter table "public"."student_transport_assignments" add constraint "student_transport_assignments_transport_mode_check" CHECK (((transport_mode)::text = ANY ((ARRAY['school_bus'::character varying, 'parent_pickup'::character varying, 'private_transport'::character varying, 'walking'::character varying])::text[]))) not valid;

alter table "public"."student_transport_assignments" validate constraint "student_transport_assignments_transport_mode_check";

alter table "public"."syllabus_coverage" add constraint "syllabus_coverage_status_check" CHECK (((status)::text = ANY ((ARRAY['not_started'::character varying, 'in_progress'::character varying, 'completed'::character varying, 'skipped'::character varying])::text[]))) not valid;

alter table "public"."syllabus_coverage" validate constraint "syllabus_coverage_status_check";

alter table "public"."tc_requests" add constraint "tc_requests_reason_for_leaving_check" CHECK (((reason_for_leaving)::text = ANY ((ARRAY['relocation'::character varying, 'completed_schooling'::character varying, 'health'::character varying, 'other'::character varying])::text[]))) not valid;

alter table "public"."tc_requests" validate constraint "tc_requests_reason_for_leaving_check";

alter table "public"."tc_requests" add constraint "tc_requests_status_check" CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying, 'issued'::character varying])::text[]))) not valid;

alter table "public"."tc_requests" validate constraint "tc_requests_status_check";

alter table "public"."teaching_plans" add constraint "teaching_plans_status_check" CHECK (((status)::text = ANY ((ARRAY['planned'::character varying, 'in_progress'::character varying, 'completed'::character varying, 'postponed'::character varying])::text[]))) not valid;

alter table "public"."teaching_plans" validate constraint "teaching_plans_status_check";

alter table "public"."teaching_plans" add constraint "teaching_plans_supervisor_review_status_check" CHECK (((supervisor_review_status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'changes_requested'::character varying])::text[]))) not valid;

alter table "public"."teaching_plans" validate constraint "teaching_plans_supervisor_review_status_check";

alter table "public"."transport_daily_reports" add constraint "transport_daily_reports_trip_type_check" CHECK (((trip_type)::text = ANY ((ARRAY['morning_pickup'::character varying, 'afternoon_drop'::character varying, 'special'::character varying])::text[]))) not valid;

alter table "public"."transport_daily_reports" validate constraint "transport_daily_reports_trip_type_check";

alter table "public"."transport_vehicle_documents" add constraint "transport_vehicle_documents_document_type_check" CHECK (((document_type)::text = ANY ((ARRAY['insurance'::character varying, 'permit'::character varying, 'fitness'::character varying, 'pollution'::character varying, 'tax'::character varying, 'other'::character varying])::text[]))) not valid;

alter table "public"."transport_vehicle_documents" validate constraint "transport_vehicle_documents_document_type_check";

alter table "public"."transport_vehicle_maintenance" add constraint "transport_vehicle_maintenance_maintenance_type_check" CHECK (((maintenance_type)::text = ANY ((ARRAY['routine'::character varying, 'repair'::character varying, 'inspection'::character varying, 'emergency'::character varying])::text[]))) not valid;

alter table "public"."transport_vehicle_maintenance" validate constraint "transport_vehicle_maintenance_maintenance_type_check";

alter table "public"."transport_vehicle_maintenance" add constraint "transport_vehicle_maintenance_status_check" CHECK (((status)::text = ANY ((ARRAY['scheduled'::character varying, 'in_progress'::character varying, 'completed'::character varying, 'cancelled'::character varying])::text[]))) not valid;

alter table "public"."transport_vehicle_maintenance" validate constraint "transport_vehicle_maintenance_status_check";

create or replace view "public"."student_progress_secure" as  SELECT school_id,
    student_id,
    subject_id,
    skill_area,
    baseline_score,
    current_avg_score,
    trend
   FROM public.mv_student_progress_tracking
  WHERE (((school_id IN ( SELECT profiles.school_id
           FROM public.profiles
          WHERE (profiles.user_id = auth.uid()))) AND (EXISTS ( SELECT 1
           FROM (public.user_roles ur
             JOIN public.roles_definition rd ON ((ur.role_id = rd.role_id)))
          WHERE ((ur.user_id = auth.uid()) AND ((rd.role_name)::text = ANY ((ARRAY['admin'::character varying, 'teacher'::character varying])::text[])))))) OR (student_id IN ( SELECT students.student_id
           FROM public.students
          WHERE (students.user_id = auth.uid()))) OR (student_id IN ( SELECT student_contacts.student_id
           FROM public.student_contacts
          WHERE (student_contacts.profile_user_id = auth.uid()))));


CREATE TRIGGER objects_delete_delete_prefix AFTER DELETE ON storage.objects FOR EACH ROW EXECUTE FUNCTION storage.delete_prefix_hierarchy_trigger();

CREATE TRIGGER objects_insert_create_prefix BEFORE INSERT ON storage.objects FOR EACH ROW EXECUTE FUNCTION storage.objects_insert_prefix_trigger();

CREATE TRIGGER objects_update_create_prefix BEFORE UPDATE ON storage.objects FOR EACH ROW WHEN (((new.name <> old.name) OR (new.bucket_id <> old.bucket_id))) EXECUTE FUNCTION storage.objects_update_prefix_trigger();

CREATE TRIGGER prefixes_create_hierarchy BEFORE INSERT ON storage.prefixes FOR EACH ROW WHEN ((pg_trigger_depth() < 1)) EXECUTE FUNCTION storage.prefixes_insert_trigger();

CREATE TRIGGER prefixes_delete_hierarchy AFTER DELETE ON storage.prefixes FOR EACH ROW EXECUTE FUNCTION storage.delete_prefix_hierarchy_trigger();


