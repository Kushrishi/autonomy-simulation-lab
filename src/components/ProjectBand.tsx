const repoUrl = "https://github.com/Kushrishi/navigation-replay";

// States what this page is and links it to the repository's headline result.
// The result sentence is copied from the README's "Result" section.
export default function ProjectBand() {
  return (
    <aside className="project-band" aria-label="About this page">
      <p className="project-band-what">
        An interactive route-planning and replay demo for teaching
        path-planning algorithms. The repository&apos;s main result comes from
        its separate native replay tool:
      </p>
      <p className="project-band-result">
        <span className="project-band-label">Replay tool result</span>
        The new C++ image preparation skips pixels the model never sees. The
        stage took 80.1% less time (95% interval 78.8 to 80.8) and the whole
        run 13.0% less time (10.2 to 15.1), with bit-identical model outputs in
        every run.
      </p>
      <p className="project-band-links">
        <a href={`${repoUrl}#result`}>Read the result</a>
        <a href={`${repoUrl}/blob/main/native/PAIRED_BENCHMARK.md`}>Benchmark method</a>
        <a href={`${repoUrl}/blob/main/trust/README.md`}>How far to trust this</a>
      </p>
    </aside>
  );
}
