import type { Dictionary } from "./en";

// Sinhala translations. Have a native speaker review these before launch.
const si: Dictionary = {
  common: {
    login: "පිවිසෙන්න",
    logout: "ඉවත් වන්න",
    language: "භාෂාව",
    loading: "පූරණය වෙමින්…",
    companyNotFound: "මෙම සමාගම් වෙබ් අඩවිය නොපවතී හෝ සක්‍රීය නැත.",
  },
  auth: {
    phoneLabel: "ජංගම දුරකථන අංකය",
    phonePlaceholder: "07X XXX XXXX",
    sendCode: "කේතය යවන්න",
    codeLabel: "{phone} වෙත යැවූ ඉලක්කම් 6 කේතය ඇතුළත් කරන්න",
    verify: "තහවුරු කර පිවිසෙන්න",
    resendIn: "තත්පර {seconds} කින් නැවත යැවිය හැක",
    resend: "කේතය නැවත යවන්න",
    changeNumber: "අංකය වෙනස් කරන්න",
    loggedInAs: "{phone} ලෙස පිවිසී ඇත",
    genericError: "යම් දෝෂයක් සිදු විය. කරුණාකර නැවත උත්සාහ කරන්න.",
  },
  site: {
    hero: "රියදුරෙකු සමඟ හෝ රහිතව වාහනයක් කුලියට ගන්න",
    bookCta: "වාහනයක් වෙන්කරන්න",
    loginTitle: "{company} වෙත පිවිසෙන්න",
  },
  admin: {
    title: "සමාගම් පරිපාලනය",
    loginTitle: "කාර්ය මණ්ඩල පිවිසුම",
    welcome: "සාදරයෙන් පිළිගනිමු. කළමනාකරණය කිරීමට සමාගමක් තෝරන්න.",
  },
  driver: {
    title: "රියදුරු ද්වාරය",
    loginTitle: "රියදුරු පිවිසුම",
    welcome: "ඔබගේ ගමන් මෙහි දිස්වේ.",
  },
};

export default si;
