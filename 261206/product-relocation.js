const destination = new URL(document.querySelector("#relocated-page a").href);
destination.search = window.location.search;
destination.hash = window.location.hash;
window.location.replace(destination.href);
