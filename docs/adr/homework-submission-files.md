# Homework answer attachments

A school can enable `school-homework-submission-files` to accept a PDF, PNG, or JPEG with a student's homework submission. A file can accompany a text answer or serve as the answer. The existing 20 MB limit, file signature check, and storage scanner apply. Text-only submissions keep their existing API format.

The upload uses the student's authenticated submission endpoint and the existing enrollment and deadline rules. Replaying the same text and file content returns the original submission. Parent accounts can see submission status. Teachers can request a signed link only for submissions to assignments they teach and only once the file is clean. Signed access is audited.

Local demo scanning uses the existing fake scanner. Production uses the existing pending-file behavior until a scanner marks a file clean or rejected. This flow covers online submissions and teacher review.
