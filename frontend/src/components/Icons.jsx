// Small line icons that take the text colour. No emoji, no icon library.
const svg = (children, size = 20) => (
  <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
);
export const FolderIcon = ({ size }) => svg(<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />, size);
// a tube box: a lid line over a grid of tube circles
export const BoxIcon = ({ size }) => svg(<><rect x="3" y="4" width="18" height="16" rx="2" />{[8, 12, 16].flatMap((x) => [9, 13, 17].map((y) => <circle key={x + "," + y} cx={x} cy={y} r="1.3" />))}</>, size);
export const GridIcon = ({ size }) => svg(<><rect x="4" y="4" width="6" height="6" rx="1" /><rect x="14" y="4" width="6" height="6" rx="1" /><rect x="4" y="14" width="6" height="6" rx="1" /><rect x="14" y="14" width="6" height="6" rx="1" /></>, size);
export const ListIcon = ({ size }) => svg(<><path d="M9 6h11M9 12h11M9 18h11" /><circle cx="4.5" cy="6" r=".6" /><circle cx="4.5" cy="12" r=".6" /><circle cx="4.5" cy="18" r=".6" /></>, size);
export const PlusIcon = ({ size }) => svg(<path d="M12 5v14M5 12h14" />, size);
export const EditIcon = ({ size }) => svg(<path d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4" />, size);
export const CloseIcon = ({ size }) => svg(<path d="M6 6l12 12M18 6L6 18" />, size);
export const LockIcon = ({ size }) => svg(<><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></>, size);
export const UnlockIcon = ({ size }) => svg(<><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 7-2.6" /></>, size);
