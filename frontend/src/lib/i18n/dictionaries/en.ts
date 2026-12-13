const en = {
  common: {
    login: "Log in",
    logout: "Log out",
    language: "Language",
    loading: "Loading…",
    companyNotFound: "This company website does not exist or is not active.",
  },
  auth: {
    phoneLabel: "Mobile number",
    phonePlaceholder: "07X XXX XXXX",
    sendCode: "Send code",
    codeLabel: "Enter the 6-digit code sent to {phone}",
    verify: "Verify and log in",
    resendIn: "Resend code in {seconds}s",
    resend: "Resend code",
    changeNumber: "Change number",
    loggedInAs: "Logged in as {phone}",
    genericError: "Something went wrong. Please try again.",
  },
  site: {
    hero: "Rent a vehicle with or without a driver",
    bookCta: "Book a vehicle",
    loginTitle: "Log in to {company}",
  },
  admin: {
    title: "Company admin",
    loginTitle: "Staff login",
    welcome: "Welcome. Select a company to manage.",
  },
  driver: {
    title: "Driver portal",
    loginTitle: "Driver login",
    welcome: "Your trips will appear here.",
  },
};

export default en;
export type Dictionary = typeof en;
