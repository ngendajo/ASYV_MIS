import React, {useMemo, useEffect, useRef, useState} from 'react';
import './BatchTable.css';

const BATCH = 30;

function extractText(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(extractText).join(' ');
  if (React.isValidElement(node)) {
    // Do not invoke component functions; only inspect already supplied children/values.
    return [node.props?.children, node.props?.value, node.props?.title]
      .map(extractText).join(' ');
  }
  return '';
}

function processChildren(children, filter, visible) {
  let total = 0;
  let matched = 0;
  const sections = React.Children.map(children, child => {
    if (!React.isValidElement(child)) return child;
    if (child.type === 'tbody') {
      const entries = React.Children.toArray(child.props.children);
      const filtered = entries.filter(row => {
        if (!React.isValidElement(row) || row.type !== 'tr') return true;
        total++;
        if (!filter || extractText(row).toLocaleLowerCase().includes(filter)) {
          matched++;
          return true;
        }
        return false;
      });
      const visibleRows = [];
      let used = 0;
      for (const row of filtered) {
        if (React.isValidElement(row) && row.type === 'tr') {
          if (used++ < visible) visibleRows.push(row);
        } else visibleRows.push(row);
      }
      return React.cloneElement(child, {}, visibleRows);
    }
    if (child.type === React.Fragment) {
      const nested = processChildren(child.props.children, filter, visible);
      total += nested.total;
      matched += nested.matched;
      return React.cloneElement(child, {}, nested.children);
    }
    return child;
  });
  return {children: sections, total, matched};
}

/** Uniform client-side progressive rendering for native JSX tables.
 *  Existing APIs still control server-side pagination and full-database searches.
 */
export default function BatchTable({children, className='', style, batch=BATCH, ...tableProps}) {
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(batch);
  const areaRef = useRef(null);
  const filter = query.trim().toLocaleLowerCase();
  const result = useMemo(() => processChildren(children, filter, limit), [children, filter, limit]);
  useEffect(() => { setLimit(batch); if (areaRef.current) areaRef.current.scrollTop = 0; }, [filter, batch]);
  const canLoad = result.matched > limit;
  function onScroll(e) {
    const el = e.currentTarget;
    if (canLoad && el.scrollTop + el.clientHeight >= el.scrollHeight - 80) {
      setLimit(n => n + BATCH);
    }
  }
  return <div className="asyv-batch-table">
    <div className="asyv-batch-toolbar">
      <input type="search" aria-label="Search loaded table rows"
        placeholder="Search loaded records..." value={query}
        onChange={e => setQuery(e.target.value)} />
      <span>Showing {Math.min(limit, result.matched)} of {result.matched} loaded rows{batch === Infinity ? ' · showing all' : ` · ${batch} per batch`}</span>
    </div>
    <div className="asyv-batch-scroll" ref={areaRef} onScroll={onScroll}>
      <table {...tableProps} className={className} style={style}>{result.children}</table>
      {canLoad && <div className="asyv-batch-more">
        <button type="button" onClick={() => setLimit(n => n + BATCH)}>Load next 30</button>
      </div>}
    </div>
  </div>;
}
