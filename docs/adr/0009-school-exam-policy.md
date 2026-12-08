# 0009. Exam policy, locking, and publication

**Status:** Accepted

Use configured subject pass scores, assessment weights, required subjects, grade bands, grace allocation limits, and rank method. Scores are integers in basis points and grade points are integers in hundredths. Missing marks block calculation. An absence can never receive grace. Publication requires stored results and freezes the exam's marks. Before publication, unlocking requires a separate approved workflow and writes an audit event.

Run `python backend/manage.py seed_example_grading <tenant>` to load the two clearly labelled example schemes. They are illustrative only and a school administrator must verify actual rules before using either scheme. A supplementary exam can limit enrollment to students who did not pass the original exam.

Excel templates include enrollment IDs to avoid name-based matching. Report cards use validated layout fields and tenant-owned logo assets. The Celery worker generates private PDF files with keys tied to the result and template versions.
