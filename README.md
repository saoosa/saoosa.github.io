# lin

[Read the blog](https://saoosa.github.io/) · [RSS](https://saoosa.github.io/index.xml)

GitHub Pages hosts the public edition. Saving a public change requests an immediate workflow run. Scheduled checks provide a fallback. The build reads only anonymous public pages and referenced uploads, retries if the edition changes, then publishes a fresh snapshot. Article content and images stay out of the repository history.

The verify job checks both the live homepage and version.json against the expected edition and workflow run. Cached pages check the deployed edition on load, on return to the tab and once a minute while visible.

For a manual refresh, open [Publish lin](https://github.com/saoosa/saoosa.github.io/actions/workflows/pages.yml) and run the workflow on `main`.

The site uses [PaperMod](https://github.com/adityatelange/hugo-PaperMod) and [Feather](https://feathericons.com/). Their licenses are included in each published edition.
