const icon = (drawing, size = 24) => function Icon() {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {drawing}
    </svg>
  );
};

export const Mic = icon(<><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></>);
export const Send = icon(<path d="M12 19V5M6 11l6-6 6 6" />);
export const Pin = icon(<><path d="M12 21c4-4.5 7-7.700 7-11.500a7 7 0 0 0-14 0C5 13.300 8 16.500 12 21z" /><circle cx="12" cy="9.500" r="2.500" /></>, 20);
export const Keyboard = icon(<><rect x="3" y="6" width="18" height="12" rx="2.500" /><path d="M7 10h.01M11 10h.01M15 10h.01M8 14h8" /></>);
export const Back = icon(<path d="M15 5l-7 7 7 7" />);
export const Person = icon(<><circle cx="12" cy="8" r="4" /><path d="M4.500 20.500a7.500 7.500 0 0 1 15 0" /></>);
export const Stop = icon(<path d="M7 7l10 10M17 7L7 17" />);
export const House = icon(<path d="M4 11l8-7 8 7v9H4z" />);
export const Bubble = icon(<path d="M4 5h16v11H9l-5 4z" />);
export const Clock = icon(<><circle cx="12" cy="12" r="8.500" /><path d="M12 7.500V12l3 2" /></>);
export const Bag = icon(<path d="M5 8h14l-1 13H6zM9 8a3 3 0 0 1 6 0" />);
