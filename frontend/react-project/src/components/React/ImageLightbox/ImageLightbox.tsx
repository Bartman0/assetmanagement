import React, { ReactNode, useRef, useState } from "react";
import Lightbox from "yet-another-react-lightbox";
import "yet-another-react-lightbox/styles.css";

/**
 * Images that open in a lightbox when clicked, as simple-react-lightbox's SRLWrapper did: every
 * linked image (<a href>) or plain <img> inside is a slide, a click opens the lightbox at that
 * slide, and several images make a gallery. Like SRLWrapper it wraps its children in a <div>.
 */
const ImageLightbox = ({ children }: { children: ReactNode }) => {
  const container = useRef<HTMLDivElement>(null);
  const [slides, setSlides] = useState<{ src: string }[]>([]);
  const [index, setIndex] = useState(-1);

  const open = (event: React.MouseEvent) => {
    const items = Array.from(container.current?.querySelectorAll("a[href], img") ?? []).filter(
      // An image inside a link belongs to that link.
      (element) => !(element instanceof HTMLImageElement && element.closest("a[href]"))
    );
    const clicked = (event.target as Element).closest("a[href], img");
    const link = clicked instanceof HTMLImageElement ? clicked.closest("a[href]") ?? clicked : clicked;
    const position = link ? items.indexOf(link) : -1;
    if (position < 0) {
      return;
    }
    event.preventDefault();
    setSlides(
      items.map((element) => ({
        src: element instanceof HTMLAnchorElement ? element.href : (element as HTMLImageElement).src,
      }))
    );
    setIndex(position);
  };

  return (
    <div ref={container} onClick={open}>
      {children}
      <Lightbox
        open={index >= 0}
        index={index}
        close={() => setIndex(-1)}
        slides={slides}
        // One image: no previous/next buttons and no endless loop of the same image.
        carousel={{ finite: slides.length <= 1 }}
      />
    </div>
  );
};

export default ImageLightbox;
