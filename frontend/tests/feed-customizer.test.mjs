import assert from "node:assert/strict";
import test from "node:test";
import { readFile } from "node:fs/promises";
import ts from "typescript";

const jsx = (type, props, key) => ({ type, props, key });
const gaming = { slug: "gaming", name: "Gaming", kind: "community", is_following: true };
const business = { id: "business-id", slug: "business", name: "Business", kind: "college", is_following: true };
const music = { slug: "music", name: "Music", kind: "community", is_following: false };

async function compile(path, modules) {
  const source = await readFile(new URL(path, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2017, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
  });
  const exports = {};
  new Function("require", "exports", outputText)((name) => {
    assert.ok(name in modules, `Unexpected import: ${name}`);
    return modules[name];
  }, exports);
  return exports;
}

async function harness(path, modules = {}, nested = false) {
  let hooks = [], cursor = 0, key;
  const effects = [];
  const runtime = {
    useState(initial) {
      const hook = hooks[cursor++] ??= { value: initial };
      return [hook.value, (next) => { hook.value = typeof next === "function" ? next(hook.value) : next; }];
    },
    useRef(initial) { return hooks[cursor++] ??= { current: initial }; },
    useEffect(effect, dependencies) {
      const index = cursor++;
      if (hooks[index] && dependencies.every((value, i) => Object.is(value, hooks[index].dependencies[i]))) return;
      hooks[index]?.cleanup?.();
      const hook = hooks[index] = { dependencies };
      effects.push(() => { hook.cleanup = effect(); });
    },
  };
  const component = await compile(path, { react: runtime, "react/jsx-runtime": { jsx, jsxs: jsx, Fragment: "fragment" }, ...modules });
  const unmount = () => hooks.forEach((hook) => hook.cleanup?.());
  return {
    render(props = {}) {
      cursor = 0;
      let tree = component.default(props);
      if (nested) {
        if (tree.key !== key) { unmount(); hooks = []; key = tree.key; }
        cursor = 0;
        tree = tree.type(tree.props);
      }
      effects.splice(0).forEach((effect) => effect());
      return tree;
    },
    unmount,
  };
}

function nodes(tree) {
  if (Array.isArray(tree)) return tree.flatMap(nodes);
  if (!tree || typeof tree !== "object") return [];
  return [tree, ...nodes(tree.props?.children)];
}
function text(tree) {
  if (Array.isArray(tree)) return tree.map(text).join("");
  return tree && typeof tree === "object" ? text(tree.props?.children) : typeof tree === "string" ? tree : "";
}
const button = (tree, label) => nodes(tree).find((node) => node.type === "button" && text(node) === label);
const checkbox = (tree, label) => nodes(tree).find((node) => node.type === "label" && text(node) === label)?.props.children[0];

test("customizer groups General and followed spaces before colleges, and only Apply updates the feed", async () => {
  const calls = [];
  const h = await harness("../src/components/posts/FeedCustomizer.tsx");
  const props = { spaces: [gaming, business, music], selected: ["general"], onApply: (slugs) => calls.push(slugs), loading: false, error: "", onRetry() {} };
  const render = () => h.render(props);
  let tree = render();
  const dropdown = { open: true };
  tree.props.ref.current = dropdown;
  assert.deepEqual(nodes(tree).filter((node) => node.type === "legend").map(text), ["Spaces", "Colleges"]);
  assert.equal(checkbox(tree, "General").props.checked, true);
  assert.equal(checkbox(tree, "Music"), undefined);
  checkbox(tree, "Gaming").props.onChange({ target: { checked: true } });
  checkbox(render(), "Business").props.onChange({ target: { checked: true } });
  assert.deepEqual(calls, []);
  button(render(), "Apply").props.onClick();
  assert.deepEqual(calls, [["business", "gaming", "general"]]);
  assert.equal(dropdown.open, false);
  tree = render();
  nodes(tree).find((node) => node.type === "summary").props.onClick();
  assert.equal(checkbox(render(), "Gaming").props.checked, false, "reopening discards an unapplied draft");
  checkbox(render(), "General").props.onChange({ target: { checked: false } });
  assert.equal(button(render(), "Apply").props.disabled, true);
  button(render(), "Reset to General").props.onClick();
  assert.deepEqual(calls.at(-1), ["general"]);
});

test("the dropdown supports Escape and loading/error feedback", async () => {
  const h = await harness("../src/components/posts/FeedCustomizer.tsx");
  const props = { spaces: [], selected: ["general"], onApply() {}, loading: true, error: "", onRetry() {} };
  let tree = h.render(props);
  assert.equal(button(tree, "Apply").props.disabled, true);
  let focused = false;
  const dropdown = { open: true, querySelector: () => ({ focus() { focused = true; } }) };
  tree.props.ref.current = dropdown;
  tree.props.onKeyDown({ key: "Escape" });
  assert.equal(dropdown.open, false);
  assert.equal(focused, true);
  let retried = false;
  tree = h.render({ ...props, loading: false, error: "Unable to load spaces", onRetry() { retried = true; } });
  assert.match(text(tree), /Unable to load spaces/);
  button(tree, "Retry").props.onClick();
  assert.equal(retried, true);
});

test("University applies selections, prunes unfollows, preserves refreshes and resets on account changes", async () => {
  let state = { accountId: "student-a", spaces: [gaming, business], loading: false, error: "", reload() {} };
  const h = await harness("../src/app/page.tsx", {
    "next/link": { __esModule: true, default: "Link" },
    "@/components/posts/FeedCustomizer": { __esModule: true, default: "FeedCustomizer" },
    "@/components/posts/FeedSortDropdown": { __esModule: true, default: "FeedSortDropdown" },
    "@/components/posts/PostSearch": { __esModule: true, default: "PostSearch" },
    "@/components/posts/SpaceFeed": { __esModule: true, default: "SpaceFeed" },
    "@/components/spaces/SpacesProvider": { useSpaces: () => state },
  }, true);
  const render = () => h.render();
  const component = (name) => nodes(render()).find((node) => node.type === name)?.props;
  assert.deepEqual(component("SpaceFeed").spaces, ["general"]);
  component("FeedCustomizer").onApply(["gaming", "general"]);
  component("FeedSortDropdown").onChange("top");
  assert.deepEqual(component("SpaceFeed").spaces, ["gaming", "general"]);
  assert.equal(component("SpaceFeed").sort, "top");
  state = { ...state, loading: true, spaces: [] };
  assert.equal(component("SpaceFeed"), undefined);
  state = { ...state, loading: false, spaces: [gaming, business] };
  assert.deepEqual(component("SpaceFeed").spaces, ["gaming", "general"]);
  state = { ...state, spaces: [{ ...gaming, is_following: false }, business] };
  render();
  assert.deepEqual(component("SpaceFeed").spaces, ["general"]);
  component("FeedCustomizer").onApply(["business"]);
  state = { ...state, spaces: [{ ...business, is_following: false }] };
  render();
  assert.deepEqual(component("SpaceFeed").spaces, ["general"]);
  component("FeedCustomizer").onApply(["general", "gaming"]);
  state = { ...state, accountId: "student-b", spaces: [business] };
  assert.deepEqual(component("SpaceFeed").spaces, ["general"]);
  assert.equal(component("SpaceFeed").sort, "new");
  state = { ...state, accountId: null, spaces: [] };
  assert.deepEqual(component("SpaceFeed").spaces, ["general"]);
});

test("post requests send all selected spaces and the sort on every page", async () => {
  let request;
  const { fetchPosts } = await compile("../src/lib/posts.ts", {
    "./api": { apiRequest: (...args) => { request = args; } },
  });
  const signal = new AbortController().signal;
  fetchPosts("next-page", signal, "general", "hot", ["gaming", "general", "business"]);
  const params = new URL(request[0], "http://localhost").searchParams;
  assert.deepEqual(params.getAll("spaces"), ["gaming", "general", "business"]);
  assert.equal(params.get("sort"), "hot");
  assert.equal(params.get("cursor"), "next-page");
  assert.equal(request[1].signal, signal);
  fetchPosts();
  assert.equal(new URL(request[0], "http://localhost").searchParams.get("space"), "general");
});

test("the main college stays optional after account loading and manual choices survive refreshes", async () => {
  let state = { accountId: "student-a", profile: null, spaces: [], loading: true, error: "", reload() {} };
  const h = await harness("../src/app/page.tsx", {
    "next/link": { __esModule: true, default: "Link" },
    "@/components/posts/FeedCustomizer": { __esModule: true, default: "FeedCustomizer" },
    "@/components/posts/FeedSortDropdown": { __esModule: true, default: "FeedSortDropdown" },
    "@/components/posts/PostSearch": { __esModule: true, default: "PostSearch" },
    "@/components/posts/SpaceFeed": { __esModule: true, default: "SpaceFeed" },
    "@/components/spaces/SpacesProvider": { useSpaces: () => state },
  }, true);
  const component = (name) => nodes(h.render()).find((node) => node.type === name)?.props;
  assert.deepEqual(component("SpaceFeed").spaces, ["general"]);
  state = { ...state, profile: { home_college_id: business.id }, spaces: [business], loading: false };
  assert.deepEqual(component("SpaceFeed").spaces, ["general"]);
  assert.equal(component("FeedCustomizer").homeCollegeId, business.id);
  state = { ...state, spaces: [{ ...business, is_following: false }] };
  assert.deepEqual(component("SpaceFeed").spaces, ["general"]);
  const dropdown = await harness("../src/components/posts/FeedCustomizer.tsx");
  const tree = dropdown.render(component("FeedCustomizer"));
  assert.equal(checkbox(tree, "Business").props.checked, false);
  component("FeedCustomizer").onApply(["general", "business"]);
  state = { ...state, spaces: [...state.spaces] };
  assert.deepEqual(component("SpaceFeed").spaces, ["general", "business"]);
  component("FeedCustomizer").onApply(["general"]);
  state = { ...state, spaces: [...state.spaces] };
  assert.deepEqual(component("SpaceFeed").spaces, ["general"], "a refresh must not undo an explicit deselection");
});
