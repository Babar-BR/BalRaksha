(() => {
    const menuToggle = document.querySelector(".menu-toggle");
    const navigation = document.querySelector("#primary-navigation");

    if (menuToggle && navigation) {
        document.documentElement.classList.add("has-mobile-nav");

        const closeMenu = () => {
            menuToggle.setAttribute("aria-expanded", "false");
            menuToggle.setAttribute("aria-label", "Open navigation");
            navigation.classList.remove("is-open");
        };

        menuToggle.addEventListener("click", () => {
            const isOpen = menuToggle.getAttribute("aria-expanded") === "true";
            menuToggle.setAttribute("aria-expanded", String(!isOpen));
            menuToggle.setAttribute("aria-label", isOpen ? "Open navigation" : "Close navigation");
            navigation.classList.toggle("is-open", !isOpen);
        });

        navigation.addEventListener("click", (event) => {
            if (event.target.closest("a")) {
                closeMenu();
            }
        });

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && navigation.classList.contains("is-open")) {
                closeMenu();
                menuToggle.focus();
            }
        });

        window.addEventListener("resize", () => {
            if (window.innerWidth > 820) {
                closeMenu();
            }
        });
    }

    const revealElements = document.querySelectorAll(".reveal");
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (revealElements.length && !prefersReducedMotion && "IntersectionObserver" in window) {
        document.documentElement.classList.add("has-reveal");
        const revealObserver = new IntersectionObserver((entries, observer) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("is-visible");
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.12, rootMargin: "0px 0px -24px 0px" });

        revealElements.forEach((element) => revealObserver.observe(element));
        window.setTimeout(() => {
            revealElements.forEach((element) => element.classList.add("is-visible"));
        }, 2500);
    }

    document.querySelectorAll(".record-card__photo img, .profile-photo img").forEach((image) => {
        image.addEventListener("error", () => {
            image.hidden = true;
            image.parentElement.classList.add("is-unavailable");
            image.parentElement.setAttribute("aria-label", "Photo unavailable");
        }, { once: true });
    });
})();