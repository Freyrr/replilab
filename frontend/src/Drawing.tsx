/** Una pagina e il suo disegno: le parti osservate sono piene, quelle dedotte tratteggiate. */
export function Drawing() {
  return (
    <svg viewBox="0 0 360 230" fill="none" stroke="#fff" strokeWidth="2" aria-hidden="true">
      <rect x="14" y="30" width="190" height="140" rx="6" />
      <path d="M14 52h190M28 41h.1M38 41h.1M48 41h.1" strokeLinecap="round" />
      <rect x="28" y="66" width="70" height="12" />
      <path d="M28 94h162M28 110h162M28 126h162M28 142h162" strokeWidth="1.2" />
      <rect x="150" y="64" width="40" height="16" rx="3" fill="#ffd21f" stroke="none" />
      <g strokeDasharray="6 5">
        <rect x="250" y="66" width="92" height="44" rx="4" />
        <rect x="250" y="142" width="92" height="44" rx="4" />
        <path d="M296 110v32" />
      </g>
      <path d="M190 72h30v16h30M204 142h22v22h24" stroke="#ffd21f" />
      <circle cx="250" cy="88" r="4" fill="#ffd21f" stroke="none" />
      <circle cx="250" cy="164" r="4" fill="#ffd21f" stroke="none" />
      <path d="M262 82h50M262 94h34M262 158h50M262 170h34" strokeWidth="1.2" />
      <path d="M14 192v14M204 192v14M14 199h190" strokeWidth="1" />
    </svg>
  );
}
