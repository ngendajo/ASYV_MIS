// Load one server page only in response to downward scrolling in this table.
export function watchPageScroll(root, enabled, load) {
  if (!root || !enabled) return;
  let last = root.scrollTop, requested = false;
  const handle = () => {
    const top = root.scrollTop;
    const down = top > last;
    last = top;
    if (!requested && down && top + root.clientHeight >= root.scrollHeight - 48) {
      requested = true;
      load();
    }
  };
  root.addEventListener('scroll', handle, {passive:true});
  return () => root.removeEventListener('scroll', handle);
}
