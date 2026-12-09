# ShikshaOS role र feature list

यो सूची `demo-school` का seeded permissions र Admin तथा Family Portal का demo menus बाट तयार गरिएको हो। School ले feature enable गरेको र सम्बन्धित record assign भएको अवस्थामा optional सुविधा चल्छ। **API** उल्लेख भएका कामका लागि छुट्टै demo menu उपलब्ध छैन।

| Role | Demo landing | उपलब्ध features |
| --- | --- | --- |
| **Super Admin / Pilot** | Pilot tools | School onboarding, pilot import, reports र audit। School Admin का modules सहित role configuration, finance configuration वा reversal, wallet cash top-up र payroll administration। **Pilot** ले Super Admin कै demo खोल्छ। |
| **Owner** | Students | School administration, roles, finance setup र reversal, cash top-up, payroll setup/approval, notification credits र workflow configuration का grants। |
| **Admin** | Students | Admissions, student/guardian/staff directory, documents, qualifications, teaching assignments, ID PDF, student progress, academic setup, attendance, exams, fees र finance, users, school email queue, canteen POS, camera registration, gate desk, wallet card issue/block, question review/PDF र Workspace preview। Bus setup र trip controls API बाट। |
| **Principal** | Students | Admissions, student records/progress, academic setup, attendance, exams, Teacher tools, question bank/review र camera list। Fee/finance read, payroll approval, school identity management र pilot import का अतिरिक्त API grants छन्। |
| **Coordinator** | Students | Student records/progress, admissions, academic setup, attendance, exams, Teacher tools, question bank/review। HR leave र notification का API grants छन्। |
| **Teacher** | Teacher tools | आफ्नो assigned class को timetable, notices र homework, parent messages, roll call, exam marks र question drafts/approved paper export। Assigned student progress API छ। Question approval reviewer role बाट हुन्छ। |
| **Accountant** | Finance | Finance reports, fee collection र receipts। Wallet cash top-up र payroll का API grants छन्। |
| **Parent** | Family Portal | आफूमा linked बच्चाको attendance, fees/payments/receipts, published results, notices, homework status, leave request, wallet history/monthly statement, assigned bus, teacher messages, AI Assistant र reminder preferences। सक्रिय primary guardian भए consent grant/withdraw गर्न मिल्छ। |
| **Student** | Family Portal | आफ्नै attendance, fees/results, notices, wallet/history, assigned bus, leave request र AI Assistant। आफ्नो current class को text homework submit गर्न मिल्छ। Teacher messaging र guardian consent grant Parent role मा छन्। |
| **Canteen Vendor** | Canteen POS | आफ्नो assigned shop को catalog, barcode खोजी, cart, prepaid wallet card checkout र receipt। Stock र wallet balance checkout मा update हुन्छ। |
| **Gate Operator** | Gate check-in | Student wallet card बाट arrival/departure record र camera inventory हेर्ने सुविधा। |
| **Nurse** | Demo profile | Health/Nurse module बाँकी छ। |
| **Receptionist** | Demo profile | छुट्टै Receptionist workspace बाँकी छ। |

### Demo, permissions र release

- Admin र Family Portal दुवैमा English/Nepali र System/Light/Dark theme उपलब्ध छन्।
- Bus position देखिन assigned bus र active trip चाहिन्छ। CCTV मा camera inventory उपलब्ध छ। Live video gateway र signed playback बाँकी छन्।
- Question bank को generation sample provider बाट चल्छ र paper बनाउन reviewer approval चाहिन्छ। Google Workspace preview local simulation हो।
- Online gateway, face enrollment तथा केही workflow का production inputs [release blockers](release-blockers.md) मा छन्। module अनुसार बाँकी काम [build log](BUILD_LOG.md) मा छ.
