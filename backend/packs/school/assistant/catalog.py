from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Topic:
    code: str
    destination: str
    permission: str
    module: str
    vocabulary: str


WORKSPACE = (
    Topic(
        "attendance",
        "attendance",
        "school.attendance.mark",
        "attendance",
        "attendance present absent roster mark hajiri हाजिरी उपस्थिति अनुपस्थित",
    ),
    Topic(
        "collection",
        "fees",
        "school.fees.collect",
        "fees",
        "collect collection fees fee cash payment receipt tuition dues शुल्क फी पैसा रसिद संकलन",
    ),
    Topic(
        "exam",
        "exams",
        "school.exams.mark",
        "exams",
        "exam exams results marks marksheet grade परीक्षा नतिजा अंक मार्कसिट ग्रेड",
    ),
    Topic(
        "students",
        "students",
        "school.students.read",
        "",
        "students student directory enrollment record विद्यार्थी भर्ना विवरण",
    ),
    Topic(
        "admissions",
        "admissions",
        "school.admissions.manage",
        "",
        "admission admissions applicant applications enroll आवेदन प्रवेश नयाँ भर्ना",
    ),
    Topic(
        "finance",
        "finance",
        "finance.read",
        "",
        "finance accounting ledger journal trial balance accounts खाता लेखा लेजर हिसाब",
    ),
    Topic(
        "imports",
        "pilotTools",
        "pilot.import",
        "",
        "import imports csv xlsx excel migration bulk spreadsheet आयात एक्सेल माइग्रेसन",
    ),
)

FAMILY = (
    Topic(
        "balance",
        "fees",
        "school.portal.read",
        "fees",
        "fees fee payment balance outstanding due dues receipt amount school shulka "
        "शुल्क बाँकी रकम तिर्ने रसिद",
    ),
    Topic(
        "attendance_overview",
        "overview",
        "school.portal.read",
        "attendance",
        "attendance present absent absence days late hajiri हाजिरी उपस्थिति अनुपस्थित कति दिन",
    ),
    Topic(
        "results",
        "results",
        "school.portal.read",
        "exams",
        "exam results result grade report marksheet grades natija परीक्षा नतिजा अंक ग्रेड",
    ),
    Topic(
        "homework",
        "homework",
        "school.portal.read",
        "",
        "homework assignment assignments गृहकार्य होमवर्क असाइनमेन्ट",
    ),
    Topic(
        "notices",
        "notices",
        "school.portal.read",
        "",
        "notice notices announcement announcements news सूचना जानकारी",
    ),
    Topic(
        "leave",
        "leave",
        "school.portal.read",
        "attendance",
        "leave vacation sick application bida बिदा छुट्टी निवेदन बिरामी",
    ),
    Topic(
        "messages",
        "messages",
        "school.portal.messages",
        "",
        "message messages chat teacher contact send सन्देश शिक्षक सम्पर्क",
    ),
)
