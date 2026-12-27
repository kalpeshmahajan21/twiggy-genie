import { speakable } from "./voice.js";

// How the voice says the names. The screen always shows the name of the menu.
// In a Hindi sentence a name is written in Hindi letters, because the voice reads English letters there in a strange way.
export const HINDI_NAMES = {
  "Aloo Paratha": "आलू पराठा", "Bhel Puri": "भेल पूरी", "Butter Chicken": "बटर चिकन", "Chettinad Chicken": "चेट्टीनाड चिकन", "Chicken Kathi Roll": "चिकन काठी रोल",
  "Chilli Paneer": "चिली पनीर", "Chocolate Brownie": "चॉकलेट ब्राउनी", "Chole Bhature": "छोले भटूरे", "Crab Masala": "क्रैब मसाला", Dabeli: "दाबेली",
  "Dal Makhani": "दाल मखनी", "Egg Biryani": "एग बिरयानी", "Egg Fried Rice": "एग फ्राइड राइस", "Fish Fry": "फिश फ्राई", "Fruit Custard": "फ्रूट कस्टर्ड",
  "Grilled Chicken Bowl": "ग्रिल्ड चिकन बाउल", "Gulab Jamun": "गुलाब जामुन", "Hyderabadi Chicken Biryani": "हैदराबादी चिकन बिरयानी", "Idli Sambar": "इडली सांभर", "Jeera Rice": "जीरा राइस",
  "Kadai Paneer": "कढ़ाई पनीर", "Kung Pao Chicken": "कुंग पाओ चिकन", "Lemon Rice": "लेमन राइस", "Masala Dosa": "मसाला डोसा", "Medu Vada": "मेदु वड़ा",
  "Millet Khichdi": "मिलेट खिचड़ी", "Mutton Biryani": "मटन बिरयानी", "Mysore Masala Dosa": "मैसूर मसाला डोसा", "Paneer Biryani": "पनीर बिरयानी", "Paneer Butter Masala": "पनीर बटर मसाला",
  "Paneer Tikka Salad": "पनीर टिक्का सलाद", "Pani Puri": "पानी पूरी", "Pav Bhaji": "पाव भाजी", "Peanut Chikki": "पीनट चिक्की", "Prawn Curry": "प्रॉन करी",
  "Quinoa Salad": "किनोआ सलाद", Rasmalai: "रसमलाई", "Rava Upma": "रवा उपमा", "Rogan Josh": "रोगन जोश", "Schezwan Fried Rice": "शेज़वान फ्राइड राइस",
  "Sprouts Chaat": "स्प्राउट्स चाट", "Vada Pav": "वड़ा पाव", "Veg Dum Biryani": "वेज दम बिरयानी", "Veg Hakka Noodles": "वेज हक्का नूडल्स", "Veg Manchurian": "वेज मंचूरियन", "Veg Thali": "वेज थाली",
};
// "Large" stays English: we listened to all of them, and "लार्ज" comes out as "laj".
const HINDI_SIZES = { Large: "large", Regular: "रेगुलर", Combo: "कॉम्बो", Special: "स्पेशल", Coastal: "कोस्टल" };
const ENGLISH_WORDS = { Schezwan: "Shezwan" }; // only what the voice says wrong

const either = (words) => words.toSorted((a, b) => b.length - a.length).join("|");
const NAME = new RegExp(`(?<![A-Za-z])(${either(Object.keys(HINDI_NAMES))})(?![A-Za-z])`, "gi");
const SIZE = new RegExp(`\\((${either(Object.keys(HINDI_SIZES))})\\)`, "g");
const PLACE = /([A-Z][a-z]+ (?:Cafe|Co|Corner|Darbar|Express|House|Hub|Junction|Kitchen|Point)) (\d+)(?!\d)/g; // "Grill Cafe 59"
const nameOf = Object.fromEntries(Object.keys(HINDI_NAMES).map((name) => [name.toLowerCase(), name]));

// Returns a function for this text and for its beginnings (glow.js needs those). places: the restaurants of the list on the page.
export function spellerOf(text, places = []) {
  const isHindi = /[\u0900-\u097f]/.test(text);
  const known = {}; // "Grill Cafe" -> the numbers that we know of it
  for (const [, name, number] of [text, ...places].join("\n").matchAll(PLACE)) (known[name] ??= new Set()).add(number);
  return (part) => {
    const named = part.replace(PLACE, (all, name) => (known[name]?.size > 1 ? all : name));
    const spelled = isHindi
      ? named.replace(NAME, (name) => HINDI_NAMES[nameOf[name.toLowerCase()]]).replace(SIZE, (_, size) => HINDI_SIZES[size])
      : named.replace(/[A-Z][a-z]+/g, (word) => ENGLISH_WORDS[word] ?? word).replace(SIZE, "$1");
    return speakable(spelled, isHindi);
  };
}

export const spokenForm = (text, places) => spellerOf(text, places)(text);
