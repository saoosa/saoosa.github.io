# lin

[Read the blog](https://saoosa.github.io/) · [RSS](https://saoosa.github.io/index.xml)

The owner can append `/admin` to the blog URL to open the profile editor. The build creates a fixed redirect to the authenticated editor. GitHub Pages never receives an editor session, credentials, or drafts.

Search results should point to the normal Pages URLs. Recovery copies under `/editions/` keep each page's canonical link and carry a separate `noindex` tag. The public homepage must remain indexable.

GitHub Pages hosts the public edition. Saving a public change requests an immediate workflow run. Scheduled checks provide a fallback. The build reads only anonymous public pages and referenced uploads, retries if the edition changes, then publishes a fresh snapshot. Article content and images stay out of the repository history.

The verify job checks the live homepage, its versioned copy, version.json and the admin redirect. Cached pages check on load, on return to the tab and every 30 seconds while visible. If a cache serves obsolete HTML, the reader loads the current edition from its own path and restores the canonical URL. Only the latest edition is in the deployment.

For a manual refresh, open [Publish lin](https://github.com/saoosa/saoosa.github.io/actions/workflows/pages.yml) and run the workflow on `main`.

The site uses [PaperMod](https://github.com/adityatelange/hugo-PaperMod) and [Feather](https://feathericons.com/). Their licenses are included in each published edition.
