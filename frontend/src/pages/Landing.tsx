import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { img } from "../assets/gallery";

const steps = [
  { title: "Load FITS images", detail: "ALMA continuum observations go in as they are. Missing header fields are flagged, not guessed." },
  { title: "Prepare each image", detail: "Centering, cropping and noise checks, with a quality note kept for every disk." },
  { title: "Learn a compact description", detail: "A convolutional autoencoder squeezes each image into a short vector." },
  { title: "Map the vectors", detail: "PCA and UMAP turn those vectors into a 2D picture you can read." },
  { title: "Group the disks", detail: "HDBSCAN finds clusters and leaves odd ones out as noise instead of forcing them in." },
  { title: "Inspect and export", detail: "Browse each cluster, check stability, and export a report with the seed and settings." },
];

const specs = [
  ["Input", "ALMA continuum FITS"],
  ["Model", "Convolutional autoencoder"],
  ["Reduction", "PCA and UMAP"],
  ["Clustering", "HDBSCAN"],
];

function Brand() {
  return <Link to="/" className="lx-brand" aria-label="DISKWISE home">
    <svg viewBox="0 0 40 24" width="34" height="20" aria-hidden="true"><ellipse cx="20" cy="12" rx="18" ry="7" transform="rotate(-18 20 12)" fill="none" stroke="currentColor" strokeWidth="1.5" /><circle cx="20" cy="12" r="3.2" fill="#e8743b" /></svg>
    <span>DISKWISE</span>
  </Link>;
}

export default function Landing() {
  return <div className="lx-site">
    <header className="lx-header">
      <Brand />
      <nav aria-label="Main navigation">
        <a href="#about">About</a><a href="#method">Method</a><a href="#results">Results</a><Link to="/immersive">3D explorer</Link>
      </nav>
      <div className="lx-header-end"><Link to="/login" className="lx-textlink">Sign in</Link><Link to="/register" className="lx-btn lx-btn-sm">Create account</Link></div>
    </header>

    <main>
      <section className="lx-hero">
        <img src={img.heroDiskGlow} alt="" decoding="async" />
        <motion.div className="lx-hero-copy" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .6 }}>
          <h1>Sort protoplanetary disks by what they look like.</h1>
          <p>Upload ALMA images, let an autoencoder describe them, and see which disks share rings, gaps and spirals. Every run keeps its settings and seed, so you can repeat it.</p>
          <div className="lx-actions"><Link to="/register" className="lx-btn">Upload your first dataset</Link><a href="#method" className="lx-textlink">See how it works</a></div>
        </motion.div>
        <span className="lx-credit">Illustration of a young star and its protoplanetary disk</span>
      </section>

      <dl className="lx-specs">{specs.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>

      <section className="lx-section lx-split lx-bg lx-bg-about" id="about">
        <div className="lx-prose">
          <h2>Disks come in many shapes. Sorting them by hand does not scale.</h2>
          <p>ALMA has resolved rings, gaps and spiral arms in young disks. Comparing hundreds of images by eye is slow and depends on who is looking. DISKWISE groups similar disks first, so you can start from the groups.</p>
          <p className="lx-note">Rings, gaps and spirals are candidate morphological features, not confirmed planet detections.</p>
        </div>
        <figure className="lx-fig"><img src={img.hltauTwhya} alt="HL Tau with bright concentric rings beside TW Hya with fainter rings" loading="lazy" decoding="async" /><figcaption>HL Tau and TW Hya, two ringed disks of the kind ALMA resolves.</figcaption></figure>
      </section>

      <section className="lx-section lx-method lx-bg lx-bg-method" id="method">
        <div className="lx-method-head"><h2>Six steps, each one visible</h2><p>Nothing runs behind your back. Every step has its own page, its own parameters and its own output.</p></div>
        <ol className="lx-steps">{steps.map((s, i) => <li key={s.title}><span className="lx-stepno">{i + 1}</span><div><h3>{s.title}</h3><p>{s.detail}</p></div></li>)}</ol>
      </section>

      <section className="lx-section lx-bg lx-bg-results" id="results">
        <h2>What the maps look like</h2>
        <p className="lx-lede">Each disk is a point, and nearby points look alike. These plots show the kinds of views the workspace produces. They are illustrations, not results from your data.</p>
        <div className="lx-plates">
          <figure className="lx-fig a"><img src={img.umapCloud} alt="Three-dimensional cloud of colored points forming overlapping groups" loading="lazy" decoding="async" /><figcaption>A latent-space map in three dimensions, colored by cluster.</figcaption></figure>
          <figure className="lx-fig light b"><img src={img.pcaClusters} alt="PCA scatter plot of nineteen clusters with centroid stars" loading="lazy" decoding="async" /><figcaption>PCA view with cluster centroids marked.</figcaption></figure>
          <figure className="lx-fig light c"><img src={img.scatter3d} alt="Four well-separated clusters in a 3D scatter plot" loading="lazy" decoding="async" /><figcaption>Four clearly separated groups.</figcaption></figure>
          <figure className="lx-fig d"><img src={img.cleanImaging} alt="Model, CLEAN and high-resolution CLEAN images of a ring" loading="lazy" decoding="async" /><figcaption>Model and CLEAN reconstructions of a ringed source.</figcaption></figure>
          <figure className="lx-fig light e"><img src={img.correlationPanels} alt="Panels of scatter plots, residual histogram and correlation bars" loading="lazy" decoding="async" /><figcaption>Statistical panels in the style used for validation.</figcaption></figure>
        </div>
      </section>

      <section className="lx-explorer">
        <img src={img.blackholeDisk} alt="" loading="lazy" decoding="async" />
        <div>
          <h2>Turn a disk around</h2>
          <p>Open the 3D explorer to rotate a disk and see where it sits among the clusters. No account needed.</p>
          <Link className="lx-btn" to="/immersive">Open the 3D explorer</Link>
        </div>
      </section>

      <section className="lx-closing">
        <img src={img.solarSystem} alt="" loading="lazy" decoding="async" />
        <div>
          <h2>Start with ten images.</h2>
          <p>Make an account, upload a few FITS files, and run the pipeline end to end.</p>
          <Link to="/register" className="lx-btn">Create account</Link>
        </div>
      </section>
    </main>

    <footer className="lx-footer"><Brand /><span>Unsupervised clustering of protoplanetary disks</span><nav><a href="#method">Method</a><a href="#about">About</a><a href="mailto:research@example.org">Contact</a></nav></footer>
  </div>;
}
