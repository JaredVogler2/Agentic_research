# Requirements: weekly CC4 rework summary (synthetic)

R1. WHEN a CC4 job has a work_date within the inclusive range THE SYSTEM SHALL count the job and add its actual_hours in hours to the total.
R2. WHEN a CC4 job is counted THE SYSTEM SHALL attribute the job ID, its count and its actual_hours in hours to its aircraft group.
R3. WHEN results arrive in pages THE SYSTEM SHALL read every page until next is null.
R4. WHEN a job ID appears more than once across pages THE SYSTEM SHALL count it once using the last occurrence.
R5. WHEN a job is near the range end THE SYSTEM SHALL flag it for review.

E1. Range 2026-12-01 to 2026-12-07 with J1 on 2026-12-02 for 2.0 hours and J2 on 2026-12-03 for 1.0 hours gives a total of 3.0 hours.
E2. Two pages holding J1 and then J2 give a count of 2.

Relations: R1 with R2, R3 with R4.
