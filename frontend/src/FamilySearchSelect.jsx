import React, { useEffect, useMemo, useRef, useState } from 'react';
import './FamilySearchSelect.css';

/** A searchable, grade-aware family selector. Keeps the numeric FK only internally. */
export default function FamilySearchSelect({
  label = 'Family', value = '', onChange, families = [], required = false,
}) {
  const rootRef = useRef(null);
  const inputRef = useRef(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const selected = useMemo(() => families.find(f => String(f.id) === String(value)), [families, value]);
  const display = f => `${f.name || 'Unnamed family'}${f.grade ? ` — ${f.grade}` : ''}`;
  const options = useMemo(() => {
    const q = query.trim().toLocaleLowerCase();
    return families.filter(f => !q || display(f).toLocaleLowerCase().includes(q))
      .sort((a, b) => display(a).localeCompare(display(b)))
      .slice(0, 40);
  }, [families, query]);

  useEffect(() => {
    const close = event => {
      if (!rootRef.current?.contains(event.target)) { setOpen(false); setQuery(''); }
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  function choose(f) {
    onChange(String(f.id));
    setQuery(''); setOpen(false); setActive(0);
  }
  function keyboard(event) {
    if (event.key === 'ArrowDown') {
      event.preventDefault(); setOpen(true); setActive(i => Math.min(i + 1, options.length - 1));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault(); setActive(i => Math.max(0, i - 1));
    } else if (event.key === 'Enter' && open && options[active]) {
      event.preventDefault(); choose(options[active]);
    } else if (event.key === 'Escape') {
      setOpen(false); setQuery('');
    }
  }
  const listId = 'family-choice-' + React.useId().replace(/:/g, '');
  useEffect(() => {
    if (inputRef.current) inputRef.current.setCustomValidity(required && !value ? 'Please select a family from the search results.' : '');
  }, [required, value]);
  return (
    <div className="field family-chooser" ref={rootRef}>
      <label htmlFor={listId + '-input'}>{label}</label>
      <input
        id={listId + '-input'} ref={inputRef} type="text"
        role="combobox" aria-autocomplete="list" aria-expanded={open}
        aria-controls={listId} autoComplete="off"
        required={required}
        value={open ? query : (selected ? display(selected) : '')}
        onFocus={() => { setQuery(''); setOpen(true); setActive(0); }}
        onChange={e => { onChange(''); setQuery(e.target.value); setOpen(true); setActive(0); }}
        onKeyDown={keyboard}
        placeholder="Search family name or grade / cohort..."
      />
      {open && <div id={listId} role="listbox" className="family-results">
        {options.length ? options.map((f, i) => <button
          key={f.id} type="button" role="option"
          aria-selected={String(f.id) === String(value)}
          className={'family-option' + (i === active ? ' active' : '')}
          onMouseDown={e => e.preventDefault()}
          onClick={() => choose(f)}
        >
          <span>{f.name}</span><small>{f.grade || 'Grade not assigned'}</small>
        </button>) : <div className="family-no-results">No matching family found</div>}
        {options.length === 40 && <small className="family-hint">Showing first 40 matches. Type more to narrow results.</small>}
      </div>}
      {selected && <small className="family-current">Selected: {display(selected)}</small>}
    </div>
  );
}
