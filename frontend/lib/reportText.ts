// The report's fixed words in each language. The graded text itself comes from the API.
import type { Language, Verdict } from "./api";

interface ReportText {
  locale: string | undefined; levels: Record<string, string>; verdicts: Record<Verdict, string>;
  sample: string; onlyHere: string; title: string; answered: (n: number, total: number) => string;
  strengths: string; improve: string; structure: string; byQuestion: string; again: string; note: string;
  yourAnswer: string; youSaid: string; why: string; strong: string;
  download: string; preparing: string; grading: string; gradingTime: string;
}

export const REPORT_TEXT: Record<Language, ReportText> = {
  en: {
    locale: undefined,
    levels: { "0-1": "Junior (0–1 yrs)", "1-3": "1–3 yrs", "3-5": "3–5 yrs", "5+": "Senior (5+ yrs)" },
    verdicts: { correct: "Correct", partially_correct: "Partially correct", incorrect: "Incorrect", not_answered: "Not answered" },
    sample: "Sample report · fictional candidate",
    onlyHere: "Only in this tab · download the PDF to keep it",
    title: "Your interview report",
    answered: (n, total) => `${n} of ${total} questions answered`,
    strengths: "Strengths", improve: "Areas to improve", structure: "How you structured your answers",
    byQuestion: "Question by question", again: "Practice again",
    note: "The transcript was made by speech recognition, so small wording errors in quotes are expected.",
    yourAnswer: "Your answer", youSaid: "What you said", why: "Why", strong: "What a strong answer covers",
    download: "Download PDF", preparing: "Preparing PDF…",
    grading: "Grading your answers…", gradingTime: "This takes about 20 seconds.",
  },
  ar: {
    locale: "ar-SA-u-ca-gregory-nu-latn", // Gregorian dates and 0-9 digits, as in the rest of the report
    levels: { "0-1": "مبتدئ (0–1 سنة)", "1-3": "1–3 سنوات", "3-5": "3–5 سنوات", "5+": "خبير (+5 سنوات)" },
    verdicts: { correct: "صحيحة", partially_correct: "صحيحة جزئيًا", incorrect: "غير صحيحة", not_answered: "بدون إجابة" },
    sample: "تقرير تجريبي · شخصية خيالية",
    onlyHere: "موجود في هذه الصفحة فقط · نزّل ملف PDF للاحتفاظ به",
    title: "تقرير مقابلتك",
    answered: (n, total) => `الأسئلة المطروحة: ${n} من ${total}`,
    strengths: "نقاط القوة", improve: "نقاط للتحسين", structure: "ترتيب إجاباتك",
    byQuestion: "سؤال بسؤال", again: "تدرّب مرة ثانية",
    note: "كُتب نص المقابلة بالتعرف الآلي على الصوت، لذلك قد تظهر أخطاء بسيطة في الاقتباسات.",
    yourAnswer: "إجابتك", youSaid: "ما قلته", why: "السبب", strong: "ما تغطيه الإجابة القوية",
    download: "تنزيل PDF", preparing: "جارٍ تجهيز PDF…",
    grading: "جارٍ تقييم إجاباتك…", gradingTime: "قد يستغرق هذا دقيقة تقريبًا.",
  },
};
