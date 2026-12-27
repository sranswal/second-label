import { useId, useLayoutEffect, useRef, useState } from 'react';
import { Check, ChevronDown, Search } from 'lucide-react';
import './search-select.css';

type Choice = { value: string; label: string; code?: string; aliases?: string };
type Props = {
  title: string;
  hint?: string;
  empty?: string;
  value: string;
  choices: Choice[];
  onChange: (value: string) => void;
};

export function SearchSelect({ title, hint, empty, value, choices, onChange }: Props) {
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const open = query !== null;
  const options: Choice[] = empty ? [{ value: '', label: empty }, ...choices] : choices;
  const searchable = options.length > 6;
  const selected = options.find((o) => o.value === value);
  const terms = query?.trim().toLowerCase().split(/\s+/) ?? [];
  const matches = options.filter((o) => {
    const text = [o.label, o.code, o.aliases].join(' ').toLowerCase();
    return terms.every((t) => text.includes(t));
  });

  function show(text = '') {
    setIndex(
      text
        ? 0
        : Math.max(
            0,
            options.findIndex((o) => o.value === value),
          ),
    );
    setQuery(text);
  }

  function close(choice?: Choice) {
    setQuery(null);
    trigger.current?.focus({ preventScroll: true });
    if (choice && choice.value !== value) onChange(choice.value);
  }

  useLayoutEffect(() => {
    if (!open) return;
    const viewport = window.visualViewport;
    function place() {
      if (!trigger.current || !panel.current) return;
      const box = trigger.current.getBoundingClientRect();
      const top = viewport?.offsetTop ?? 0;
      const below = top + (viewport?.height ?? innerHeight) - box.bottom;
      const above = box.top - top;
      const up = below < 280 && above > below;
      panel.current.classList.toggle('above', up);
      panel.current.style.maxHeight =
        Math.max(134, Math.min(346, (up ? above : below) - 14)) + 'px';
    }
    place();
    panel.current
      ?.querySelector<HTMLElement>(searchable ? 'input' : '[role=listbox]')
      ?.focus({ preventScroll: true });
    viewport?.addEventListener('resize', place);
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place);
    return () => {
      viewport?.removeEventListener('resize', place);
      window.removeEventListener('resize', place);
      window.removeEventListener('scroll', place);
    };
  }, [open, searchable]);

  useLayoutEffect(() => {
    const item = panel.current?.querySelector<HTMLElement>('[data-active="true"]');
    const list = item?.parentElement;
    if (!item || !list) return;
    if (item.offsetTop < list.scrollTop) list.scrollTop = item.offsetTop;
    else if (item.offsetTop + item.offsetHeight > list.scrollTop + list.clientHeight)
      list.scrollTop = item.offsetTop + item.offsetHeight - list.clientHeight;
  }, [query, index]);

  return (
    <div
      className="picker"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setQuery(null);
      }}
    >
      <label id={id + '-title'} htmlFor={id}>
        {title}
      </label>
      <button
        ref={trigger}
        type="button"
        id={id}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? id + '-list' : undefined}
        onClick={() => (open ? close() : show())}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            show();
          } else if (
            searchable &&
            e.key.length === 1 &&
            e.key !== ' ' &&
            !e.ctrlKey &&
            !e.metaKey &&
            !e.altKey
          ) {
            e.preventDefault();
            show(e.key);
          }
        }}
      >
        <span>
          {selected?.label ?? value}
          {selected?.code && ' · ' + selected.code}
        </span>
        <ChevronDown aria-hidden="true" />
      </button>
      {open && (
        <div
          className="picker-panel"
          ref={panel}
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing) return;
            if (e.key === 'Escape') {
              e.preventDefault();
              close();
            }
            if (e.key === 'Enter' || (!searchable && e.key === ' ')) {
              e.preventDefault();
              if (matches[index]) close(matches[index]);
            }
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
              e.preventDefault();
              if (matches.length)
                setIndex(
                  (i) => (i + matches.length + (e.key === 'ArrowDown' ? 1 : -1)) % matches.length,
                );
            }
          }}
        >
          {searchable && (
            <div className="picker-search">
              <Search aria-hidden="true" />
              <input
                role="combobox"
                aria-label={'Search ' + title}
                aria-expanded="true"
                aria-controls={id + '-list'}
                aria-autocomplete="list"
                aria-activedescendant={matches[index] ? id + '-' + index : undefined}
                placeholder={hint}
                value={query}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setIndex(0);
                }}
              />
            </div>
          )}
          <div
            role="listbox"
            tabIndex={searchable ? undefined : -1}
            aria-activedescendant={!searchable && matches[index] ? id + '-' + index : undefined}
            aria-labelledby={id + '-title'}
            id={id + '-list'}
            onMouseDown={(e) => e.preventDefault()}
          >
            {matches.map((o, i) => (
              <div
                role="option"
                id={id + '-' + i}
                key={o.value}
                aria-selected={o.value === value}
                data-active={index === i}
                onClick={() => close(o)}
              >
                <span>{o.label}</span>
                {o.code && <small>{o.code}</small>}
                {o.value === value && <Check aria-hidden="true" />}
              </div>
            ))}
          </div>
          {!matches.length && <div role="status">No matches. Try another search.</div>}
        </div>
      )}
    </div>
  );
}
