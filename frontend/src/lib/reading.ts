/** Openly licensed course pages already reviewed for this project, by O*NET knowledge area. */
const mechanics = {
  title: "Classical Mechanics",
  url: "https://ocw.mit.edu/courses/8-01sc-classical-mechanics-fall-2016/pages/syllabus/",
  note: "Single Variable Calculus is a corequisite.",
};
export const reading: Record<string, { title: string; url: string; note: string } | undefined> = {
  Mechanical: mechanics,
  Physics: mechanics,
  "Engineering and Technology": {
    title: "Circuits and Electronics",
    url: "https://ocw.mit.edu/courses/6-002-circuits-and-electronics-spring-2007/pages/syllabus/",
    note: "Needs Electricity and Magnetism, and Differential Equations.",
  },
  "Economics and Accounting": {
    title: "Introduction to Financial and Managerial Accounting",
    url: "https://ocw.mit.edu/courses/15-501-introduction-to-financial-and-managerial-accounting-spring-2004/pages/syllabus/",
    note: "Check the syllabus for what to know first.",
  },
  "Computers and Electronics": {
    title: "Introduction to Computer Science and Programming in Python",
    url: "https://ocw.mit.edu/courses/6-0001-introduction-to-computer-science-and-programming-in-python-fall-2016/pages/syllabus/",
    note: "Check the syllabus for what to know first.",
  },
};
