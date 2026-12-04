import BatchTable from './BatchTable';

import React, { useEffect, useRef, useState } from 'react';
import { api } from './api';
import SmartSelect from './SmartSelect';
import {
  Plus,
  Save,
  Trash2,
  RotateCcw,
  Upload
} from 'lucide-react';

import './AdminPanel.css';
import './FamilyDisplayFix.css';

// ========================================
// ADMINISTRATION GROUPS
// ========================================

const GROUPS = {
  departments: [
    'Departments & Positions',
    ['departments', 'positions']
  ],
  academic: [
    'Academic Structure',
    [
      'academic-years',
      'terms',
      'grades',
      'families',
      'levels',
      'combinations'
    ]
  ],
  leap: [
    'LEAP Management',
    ['programs']
  ]
};

// ========================================
// FORM CONFIGURATION
// ========================================

const CONFIG = {
  departments: {
    title: 'Departments',
    fields: [
      ['name', 'Department name', 'text', true],
      ['parent', 'Parent department', 'departments'],
      ['is_active', 'Active', 'checkbox']
    ]
  },

  positions: {
    title: 'Positions',
    fields: [
      ['name', 'Position title', 'text', true]
    ]
  },

  'academic-years': {
    title: 'Academic Years',
    fields: [
      ['name', 'Year name', 'text', true],
      ['start_date', 'Start date', 'date', true],
      ['end_date', 'End date', 'date', true],
      ['is_active', 'Active', 'checkbox']
    ]
  },

  terms: {
    title: 'Terms',
    fields: [
      ['academic_year', 'Academic year', 'academic-years', true],
      ['number', 'Term', 'term', true],
      ['start_date', 'Start date', 'date', true],
      ['end_date', 'End date', 'date', true]
    ]
  },

  grades: {
    title: 'Grades / Cohorts',
    fields: [
      ['name', 'Grade / cohort name', 'text', true],
      [
        'start_academic_year',
        'Starting academic year',
        'academic-years',
        true
      ],
      [
        'end_academic_year',
        'Ending academic year',
        'academic-years'
      ]
    ]
  },

  families: {
    title: 'Families',
    fields: [
      ['name', 'Family name', 'text', true],
      ['grade', 'Grade / cohort', 'grades', true],
      ['mama', 'Family Mother (Mama)', 'mamas', true],
      ['is_active', 'Active', 'checkbox']
    ]
  },

  levels: {
    title: 'Academic Levels',
    fields: [
      ['name', 'Level name (e.g. S5)', 'text', true]
    ]
  },

  combinations: {
    title: 'Combinations',
    fields: [
      ['name', 'Combination name (e.g. MPC)', 'text', true]
    ]
  },

  programs: {
    title: 'LEAP Programs',
    fields: [
      ['program_type', 'Program type', 'program-type', true],
      ['name', 'Program name', 'text', true],
      ['is_active', 'Active', 'checkbox']
    ]
  }
};

// Canonical LEAP program types. Keep these values aligned with Django EPProgram.
const LEAP_TYPES = [
  ['sport', 'Sport'],
  ['club', 'Club'],
  ['ep_art', 'EP Art'],
  ['ep_science', 'EP Science']
];

// ========================================
// HELPERS
// ========================================

const emptyFor = category => {
  return Object.fromEntries(
    CONFIG[category].fields.map(([key, , type]) => [
      key,
      type === 'checkbox'
        ? true
        : type === 'program-type'
          ? 'club'
          : type === 'term'
            ? '1'
            : ''
    ])
  );
};

const errorText = error => {
  if (typeof error === 'string') return error;
  return error?.message || JSON.stringify(error);
};

const unwrap = response => {
  if (Array.isArray(response)) return response;
  return Array.isArray(response?.results)
    ? response.results
    : [];
};

// ========================================
// ADMIN PANEL
// ========================================

export default function AdminPanel({
  section,
  token,
  onChanged,
  onOpenBulk
}) {

  const initialKind = () =>
    GROUPS[section]?.[1]?.[0] || 'departments';

  // Current administration section
  const [kind, setKind] = useState(initialKind);

  // Records and reference data
  const [records, setRecords] = useState([]);
  const [refs, setRefs] = useState({});

  // Editor
  const [edit, setEdit] = useState(null);

  // Notifications
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Loading
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);

  // Search and pagination
  const [search, setSearch] = useState('');
  const [count, setCount] = useState(0);

  // Refs
  const listRef = useRef(null);
  const watcherRef = useRef(null);

  const fetchVersion = useRef(0);
  const loadingRef = useRef(false);
  const pageRef = useRef(0);
  const countRef = useRef(0);
  const loadedRef = useRef(0);

  const tabs = GROUPS[section]?.[1] || [];
  const conf = CONFIG[kind] || CONFIG.departments;
  const fields = conf.fields;

  // ========================================
  // SECTION CHANGE
  // ========================================

  useEffect(() => {
    setKind(initialKind());
    setEdit(null);
    setSearch('');
    setError('');
    setNotice('');
  }, [section]);

  // ========================================
  // LOAD REFERENCE DATA
  // ========================================

  async function loadRefs() {
    try {
      const categories = Object.keys(CONFIG);

      const requests = [
        ...categories.map(async category => {
          const response = await api(
            `registry/manage/${category}/?choices=1`,
            { token }
          );

          return [category, unwrap(response)];
        }),

        (async () => {
          const response = await api(
            'registry/manage/family-mamas/',
            { token }
          );

          return ['mamas', unwrap(response)];
        })()
      ];

      const results = await Promise.all(requests);

      setRefs(Object.fromEntries(results));

    } catch (err) {
      setError(
        'Reference data could not be loaded: ' +
        errorText(err)
      );
    }
  }

  // ========================================
  // FETCH PAGINATED RECORDS
  // ========================================

  async function fetchPage(
    requestedPage,
    replace = false,
    query = '',
    version = fetchVersion.current
  ) {
    if (loadingRef.current && !replace) return;

    loadingRef.current = true;
    setLoading(true);

    try {
      const endpoint =
        `registry/manage/${kind}/` +
        `?page=${requestedPage}` +
        `&search=${encodeURIComponent(query)}`;

      const response = await api(endpoint, { token });

      // Ignore responses from older searches.
      if (fetchVersion.current !== version) return;

      const items = unwrap(response);

      setRecords(previous => {
        const merged = replace
          ? items
          : [
              ...previous,
              ...items.filter(
                item => !previous.some(
                  old => String(old.id) === String(item.id)
                )
              )
            ];

        loadedRef.current = merged.length;

        return merged;
      });

      pageRef.current = requestedPage;

      // The backend should return a paginated
      // response containing count and results.
      const total = Number(
        response?.count ?? items.length
      );

      countRef.current = total;
      setCount(total);

    } catch (err) {
      if (fetchVersion.current === version) {
        setError(errorText(err));
      }

    } finally {
      if (fetchVersion.current === version) {
        loadingRef.current = false;
        setLoading(false);
      }
    }
  }

  // ========================================
  // RESET AND LOAD RECORDS
  // ========================================

  useEffect(() => {
    if (!token) {
      ++fetchVersion.current;
      loadingRef.current = false;
      loadedRef.current = 0;
      pageRef.current = 0;
      countRef.current = 0;
      setRecords([]);
      setCount(0);
      setLoading(false);
      return;
    }

    const version = ++fetchVersion.current;

    // Invalidate pending requests when the
    // category or search changes.
    loadingRef.current = false;
    loadedRef.current = 0;
    pageRef.current = 0;
    countRef.current = 0;

    setRecords([]);
    setCount(0);
    setLoading(false);
    setError('');

    const timer = setTimeout(() => {
      fetchPage(1, true, search, version);
    }, 250);

    return () => {
      clearTimeout(timer);
      ++fetchVersion.current;
    };

  }, [kind, token, search]);

  // ========================================
  // LOAD DROPDOWN OPTIONS
  // ========================================

  useEffect(() => {
    if (token) {
      loadRefs();
    }
  }, [token]);

  // ========================================
  // INFINITE SCROLLING
  // ========================================

  useEffect(() => {
    if (
      !listRef.current ||
      !watcherRef.current ||
      !token
    ) return;

    const observer = new IntersectionObserver(
      entries => {
        if (!entries[0]?.isIntersecting) return;

        if (loadingRef.current) return;

        if (loadedRef.current >= countRef.current) {
          return;
        }

        if (!pageRef.current) return;

        fetchPage(
          pageRef.current + 1,
          false,
          search,
          fetchVersion.current
        );
      },
      {
        root: listRef.current,
        rootMargin: '120px'
      }
    );

    observer.observe(watcherRef.current);

    return () => observer.disconnect();

  }, [kind, token, search, records.length, count]);

  // ========================================
  // REFRESH
  // ========================================

  async function refresh() {
    const version = ++fetchVersion.current;

    loadingRef.current = false;
    loadedRef.current = 0;
    pageRef.current = 0;
    countRef.current = 0;

    setRecords([]);
    setCount(0);
    setLoading(false);
    setError('');

    await Promise.all([
      loadRefs(),
      fetchPage(1, true, search, version)
    ]);
  }

  // ========================================
  // CREATE OR UPDATE
  // ========================================

  async function save(event) {
    event.preventDefault();

    if (!edit || busy) return;

    if (kind === 'programs' && !LEAP_TYPES.some(([code]) => code === edit.program_type)) {
      setError('Choose one of Sport, Club, EP Art or EP Science before saving this program.');
      return;
    }

    setBusy(true);
    setError('');
    setNotice('');

    try {
      const data = {};

      for (const [key, , type] of fields) {
        const value = edit[key];

        if (type === 'checkbox') {
          data[key] = Boolean(value);

        } else if (
          value === '' ||
          value === null ||
          value === undefined
        ) {
          data[key] = type === 'text' ? '' : null;

        } else if (
          type === 'term' ||
          [
            'academic-years',
            'grades',
            'departments',
            'mamas'
          ].includes(type)
        ) {
          data[key] = Number(value);

        } else {
          data[key] = value;
        }
      }

      const isUpdate = Boolean(edit.id);

      const endpoint =
        `registry/manage/${kind}/` +
        (isUpdate ? `${edit.id}/` : '');

      await api(endpoint, {
        token,
        method: isUpdate ? 'PATCH' : 'POST',
        body: data
      });

      setNotice(
        isUpdate
          ? 'Record updated successfully.'
          : 'Record created successfully.'
      );

      setEdit(null);

      await refresh();

      onChanged?.();

    } catch (err) {
      setError(errorText(err));

    } finally {
      setBusy(false);
    }
  }

  // ========================================
  // DELETE RECORD
  // ========================================

  async function remove(row) {
    if (busy) return;

    const confirmed = window.confirm(
      `Delete ${row.name || 'this record'}?\n\n` +
      'Records referenced elsewhere cannot be deleted.'
    );

    if (!confirmed) return;

    setBusy(true);
    setError('');
    setNotice('');

    try {
      await api(
        `registry/manage/${kind}/${row.id}/`,
        {
          token,
          method: 'DELETE'
        }
      );

      setNotice('Record deleted successfully.');

      await refresh();

      onChanged?.();

    } catch (err) {
      setError(errorText(err));

    } finally {
      setBusy(false);
    }
  }

  // ========================================
  // DISPLAY TABLE VALUES
  // ========================================

  function display(field, value) {
    const type = field[2];

    if (
      value === null ||
      value === undefined ||
      value === ''
    ) {
      return '—';
    }

    if (type === 'checkbox') {
      return value ? 'Yes' : 'No';
    }

    if (type === 'term') {
      return `Term ${value}`;
    }

    if (type === 'program-type') {
      return LEAP_TYPES.find(([code]) => code === value)?.[1] || (value === 'ep' ? 'EP (legacy — classify)' : String(value));
    }

    if (type === 'mamas') {
      const mama = (refs.mamas || []).find(
        item => String(item.id) === String(value)
      );

      if (!mama) {
        return 'Mama assignment not resolved';
      }

      return (
        mama.label ||
        [
          mama.name,
          mama.phone ? `(${mama.phone})` : ''
        ].filter(Boolean).join(' ')
      );
    }

    if (CONFIG[type]) {
      const linked = (refs[type] || []).find(
        item => String(item.id) === String(value)
      );

      return (
        linked?.name ||
        `Unresolved ${type} reference`
      );
    }

    return String(value);
  }

  // ========================================
  // SMART SELECT OPTIONS
  // ========================================

  function selectionOptions(type) {
    if (type === 'term') {
      return [
        ['1', 'Term 1'],
        ['2', 'Term 2'],
        ['3', 'Term 3']
      ];
    }

    if (type === 'program-type') {
      // Existing legacy EP records remain identifiable until migrated.
      // New programs can only select one of the four supported types.
      return edit?.program_type === 'ep'
        ? [['ep', 'EP (legacy — choose Art or Science)'], ...LEAP_TYPES]
        : LEAP_TYPES;
    }

    const options = [
      ['', 'Select...']
    ];

    const available = (refs[type] || []).filter(
      item => {
        // A department cannot be its own parent.
        if (
          kind === 'departments' &&
          edit?.id &&
          String(edit.id) === String(item.id)
        ) {
          return false;
        }

        // Preserve an already assigned Mama,
        // even if not eligible for new assignments.
        if (type === 'mamas') {
          return (
            item.eligible ||
            String(item.id) === String(edit?.mama)
          );
        }

        return true;
      }
    );

    available.forEach(item => {
      options.push([
        String(item.id),
        item.label ||
        item.name ||
        `Term ${item.number}`
      ]);
    });

    return options;
  }

  // ========================================
  // RENDER
  // ========================================

  return (
    <section className="admin-workspace">

      {/* HEADER */}

      <div className="admin-heading">
        <div>
          <p className="section-overline">
            ADMINISTRATION
          </p>

          <h1>
            {GROUPS[section]?.[0] || 'Administration'}
          </h1>

          <p className="muted">
            Manage departments, academic structure,
            families and LEAP programs.
          </p>
        </div>

        <button
          type="button"
          className="button outline"
          onClick={refresh}
          disabled={busy || loading}
        >
          <RotateCcw size={17} />
          Refresh
        </button>
      </div>

      {/* ADMINISTRATION TABS */}

      <nav
        className="admin-tabs"
        aria-label="Administration categories"
      >
        {tabs.map(category => (
          <button
            key={category}
            type="button"
            className={
              'admin-tab ' +
              (kind === category ? 'active' : '')
            }
            onClick={() => {
              setKind(category);
              setEdit(null);
              setError('');
              setNotice('');
              setSearch('');
            }}
          >
            {CONFIG[category].title}
          </button>
        ))}
      </nav>

      {/* NOTIFICATIONS */}

      {error && (
        <div className="err" role="alert">
          {error}
        </div>
      )}

      {notice && (
        <p className="admin-notice">
          {notice}
        </p>
      )}

      {/* ACTION TOOLBAR */}

      <div className="admin-tool">
        <h2>{conf.title}</h2>

        <div className="admin-row-actions">

          {typeof onOpenBulk === 'function' && (
            <button
              type="button"
              className="button outline"
              onClick={onOpenBulk}
            >
              <Upload size={17} />
              Bulk Registration & Updates
            </button>
          )}

          <button
            type="button"
            className="button primary"
            onClick={() => {
              setEdit(emptyFor(kind));
              setError('');
              setNotice('');
            }}
          >
            <Plus size={17} />
            Add {conf.title}
          </button>

        </div>
      </div>

      {kind === 'programs' && (
        <p className="muted">
          Choose Sport, Club, EP Art or EP Science. Student enrollment
          will only show active programs belonging to the selected type.
          Reclassify any old EP programs as EP Art or EP Science.
        </p>
      )}

      {/* CREATE / EDIT FORM */}

      {edit && (
        <form
          className="admin-editor"
          onSubmit={save}
        >

          <h3>
            {edit.id ? 'Edit' : 'Register'} {conf.title}
          </h3>

          <div className="admin-fields">

            {fields.map(
              ([key, label, type, required]) => {

                const fieldId =
                  `admin-${kind}-${key}`;

                const isSelect =
                  type === 'term' ||
                  type === 'program-type' ||
                  type === 'mamas' ||
                  Boolean(CONFIG[type]);

                return (
                  <div
                    className="field"
                    key={key}
                  >

                    <label htmlFor={fieldId}>
                      {label}
                    </label>

                    {type === 'checkbox' ? (

                      <input
                        id={fieldId}
                        type="checkbox"
                        checked={!!edit[key]}
                        onChange={event =>
                          setEdit(previous => ({
                            ...previous,
                            [key]: event.target.checked
                          }))
                        }
                      />

                    ) : isSelect ? (

                      <SmartSelect
                        label={label}
                        required={!!required}
                        value={edit[key] ?? ''}
                        options={selectionOptions(type)}
                        onChange={value =>
                          setEdit(previous => ({
                            ...previous,
                            [key]: value
                          }))
                        }
                      />

                    ) : (

                      <input
                        id={fieldId}
                        required={!!required}
                        type={
                          type === 'date'
                            ? 'date'
                            : 'text'
                        }
                        value={edit[key] ?? ''}
                        onChange={event =>
                          setEdit(previous => ({
                            ...previous,
                            [key]: event.target.value
                          }))
                        }
                      />

                    )}

                  </div>
                );
              }
            )}

          </div>

          <div className="admin-actions">

            <button
              type="button"
              className="button outline"
              onClick={() => setEdit(null)}
            >
              Cancel
            </button>

            <button
              type="submit"
              className="button primary"
              disabled={busy}
            >
              <Save size={16} />
              {busy ? 'Saving...' : 'Save'}
            </button>

          </div>
        </form>
      )}

      {/* SEARCH */}

      <input
        className="admin-search"
        aria-label={`Search ${conf.title}`}
        placeholder={
          `Search ${conf.title} by name` +
          (kind === 'families'
            ? ', grade, or Mama'
            : '') +
          '...'
        }
        value={search}
        onChange={event => {
          setSearch(event.target.value);
        }}
      />

      {/* RECORD COUNT */}

      <p className="muted">
        Showing {records.length} of {count} records
        {' · '}
        Loads more as you scroll
      </p>

      {/* DATA TABLE */}

      <div
        className="admin-table-box admin-scroll"
        ref={listRef}
      >

        <BatchTable>
          <thead>
            <tr>
              <th>ID</th>

              {fields.map(field => (
                <th key={field[0]}>
                  {field[1]}
                </th>
              ))}

              <th>Actions</th>
            </tr>
          </thead>

          <tbody>

            {records.map(row => (
              <tr key={row.id}>

                <td>{row.id}</td>

                {fields.map(field => (
                  <td key={field[0]}>
                    {display(
                      field,
                      row[field[0]]
                    )}
                  </td>
                ))}

                <td>
                  <div className="admin-row-actions">

                    <button
                      type="button"
                      className="button outline small"
                      onClick={() => {
                        setEdit({ ...row });
                        setError('');
                        setNotice('');
                      }}
                    >
                      Edit
                    </button>

                    <button
                      type="button"
                      className="button outline small"
                      title="Delete record"
                      disabled={busy}
                      onClick={() => remove(row)}
                    >
                      <Trash2 size={15} />
                    </button>

                  </div>
                </td>

              </tr>
            ))}

            {!records.length && !loading && (
              <tr>
                <td colSpan={fields.length + 2}>
                  No matching records.
                </td>
              </tr>
            )}

          </tbody>
        </BatchTable>

        {/* INFINITE SCROLL OBSERVER */}

        <div
          ref={watcherRef}
          className="admin-load-status"
        >
          {loading
            ? 'Loading records...'
            : records.length < count
              ? 'Scroll for more'
              : `Showing ${records.length} of ${count}`}
        </div>

      </div>

    </section>
  );
}
