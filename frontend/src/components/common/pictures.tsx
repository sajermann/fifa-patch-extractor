import { ImageOff, Shield, User } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { useI18n } from "@/i18n";
import { useToken } from "@/state/queries";
import { cn } from "@/lib/utils";

/** The URL of the same picture at its full size (no `size`), for the zoom. */
function fullSize(url: string) {
  const [path, query = ""] = url.split("?");
  const q = new URLSearchParams(query);
  q.delete("size");
  const rest = q.toString();
  return rest ? `${path}?${rest}` : path;
}

/** Picture of the loaded game (the URL carries the game's token); a missing or broken file shows `fallback`. A click
 * opens it big in a dialog (`zoom` = false turns that off). */
function GameImage({
  url,
  alt,
  className,
  fallback,
  available = true,
  zoom = true,
  zoomLabel,
}: {
  url: string;
  alt: string;
  className?: string;
  fallback: React.ReactNode;
  available?: boolean;
  zoom?: boolean;
  zoomLabel?: string;
}) {
  const token = useToken();
  const [failed, setFailed] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const src = `${url}${url.includes("?") ? "&" : "?"}v=${token}`;
  // a picture already in the browser's cache can finish before React listens: check it once it is on the page
  const seeLoaded = (img: HTMLImageElement | null) => {
    if (img?.complete && img.naturalWidth > 0 && loaded !== src) setLoaded(src);
  };
  if (!available || failed === src)
    return (
      <span
        className={cn(
          "inline-flex items-center justify-center text-muted-foreground/50",
          className,
        )}
      >
        {fallback}
      </span>
    );
  const big = `${fullSize(url)}${fullSize(url).includes("?") ? "&" : "?"}v=${token}`;
  const image = (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      ref={seeLoaded}
      // while it is on the way (a boot or a ball is drawn from its 3D model, seconds): a pulsing placeholder
      className={cn(
        "object-contain",
        zoom && "cursor-zoom-in",
        loaded !== src && "animate-pulse rounded bg-muted",
        className,
      )}
      onLoad={() => setLoaded(src)}
      onError={() => setFailed(src)}
      onClick={
        zoom && !zoomLabel
          ? (e) => {
              e.stopPropagation(); // a picture inside a clickable row opens itself, not the row
              setOpen(true);
            }
          : undefined
      }
    />
  );
  if (!zoom) return image;
  return (
    <>
      {!zoomLabel && image}
      {/* React events from the dialog bubble through the portal; never pass them to a clickable row. */}
      <span className="contents" onClick={(e) => e.stopPropagation()}>
        <Dialog open={open} onOpenChange={setOpen}>
          {zoomLabel && (
            <DialogTrigger type="button" title={zoomLabel} aria-label={zoomLabel} className="inline-flex max-w-full shrink-0 cursor-zoom-in rounded focus-visible:outline-2 focus-visible:outline-ring">
              {image}
            </DialogTrigger>
          )}
          <DialogContent width="picture" aria-describedby={undefined}>
            <DialogTitle className="sr-only">{alt || "picture"}</DialogTitle>
            <div className="flex max-h-[80vh] items-center justify-center overflow-auto rounded bg-[repeating-conic-gradient(#8881_0_25%,transparent_0_50%)] bg-[length:16px_16px]">
              {open && <img src={big} alt={alt} className="h-[70vh] w-full object-contain" />}
            </div>
          </DialogContent>
        </Dialog>
      </span>
    </>
  );
}

export function Crest({
  id,
  size = 64,
  className,
  noBackground,
  available,
}: {
  id: number;
  size?: number;
  className?: string;
  noBackground?: boolean;
  available?: boolean;
}) {
  return (
    <GameImage
      url={`/api/image/crest/${id}?size=${size}${noBackground ? "&nobg=true" : ""}`}
      alt=""
      className={className}
      available={available}
      fallback={<Shield className="size-1/2" />}
    />
  );
}

export function Photo({
  id,
  size = 64,
  className,
  available,
}: {
  id: number;
  size?: number;
  className?: string;
  available?: boolean;
}) {
  return (
    <GameImage
      url={`/api/image/photo/${id}?size=${size}`}
      alt=""
      className={className}
      available={available}
      fallback={<User className="size-1/2" />}
    />
  );
}

/** A league picture of the game (fpx.fifa14.LEAGUE_IMAGES). */
export type LeagueImageKind =
  | "logo"
  | "logo_dark"
  | "banner"
  | "banner_dark"
  | "small"
  | "small_dark"
  | "tiny"
  | "tiny_dark";

export function LeagueImage({
  id,
  kind = "logo",
  size,
  className,
  available,
}: {
  id: number;
  kind?: LeagueImageKind;
  size?: number;
  className?: string;
  available?: boolean;
}) {
  return (
    <GameImage
      url={`/api/image/league/${id}/${kind}${size ? `?size=${size}` : ""}`}
      alt=""
      className={className}
      available={available}
      fallback={<ImageOff className="size-1/2" />}
    />
  );
}

export function Flag({
  id,
  size = 32,
  className,
  available,
  fallback = null,
}: {
  id: number | null;
  size?: number;
  className?: string;
  available?: boolean;
  fallback?: React.ReactNode;
}) {
  if (id === null) return null;
  return (
    <GameImage
      url={`/api/image/flag/${id}?size=${size}`}
      alt=""
      className={className}
      available={available}
      fallback={fallback}
    />
  );
}

export function StadiumImage({
  id,
  variant,
  size,
  className,
}: {
  id: number;
  variant: number;
  size?: number;
  className?: string;
}) {
  return (
    <GameImage
      url={`/api/image/stadium/${id}/${variant}${size ? `?size=${size}` : ""}`}
      alt=""
      className={className}
      fallback={<ImageOff className="size-1/3" />}
    />
  );
}

/** An advertising board file (`name` = its file name): its 512x1024 picture, 16 bands. */
export function AdboardImage({
  name,
  size,
  className,
  alt = "",
}: {
  name: string;
  size?: number;
  className?: string;
  alt?: string;
}) {
  const { t } = useI18n();
  return (
    <GameImage
      url={`/api/image/adboard/${encodeURIComponent(name)}${size ? `?size=${size}` : ""}`}
      alt={alt}
      zoomLabel={alt ? t("adboards.zoom", { name: alt }) : undefined}
      className={className}
      fallback={<ImageOff className="size-1/2" />}
    />
  );
}

/** A stadium dressing file of the stadium `sid` (`name` = its file name): its 1024x512 picture. A click opens it big. */
export function DressingImage({
  sid,
  name,
  size,
  className,
}: {
  sid: number;
  name: string;
  size?: number;
  className?: string;
}) {
  return (
    <GameImage
      url={`/api/image/dressing/${sid}/${encodeURIComponent(name)}${size ? `?size=${size}` : ""}`}
      alt=""
      className={className}
      fallback={<ImageOff className="size-1/4" />}
    />
  );
}

function adboardPath(name: string) {
  return `/adboards?q=${encodeURIComponent(name)}`;
}

/** The league's board thumbnails and links in a table row. */
export function LeagueAdboards({ names, boardLink = adboardPath }: { names: string[]; boardLink?: (name: string) => string }) {
  if (!names.length) return <span className="block text-center text-muted-foreground">—</span>;
  return (
    <div className="flex flex-col items-center gap-1">
      {names.map((name) => (
        <div key={name} className="flex items-center gap-2">
          <AdboardImage name={name} size={32} alt={name} className="aspect-[1/2] w-3.5 shrink-0 rounded border object-cover" />
          <Link to={boardLink(name)} title={name} className="max-w-56 truncate text-xs/6 font-medium text-foreground underline-offset-4 hover:underline focus-visible:underline">
            {name}
          </Link>
        </div>
      ))}
    </div>
  );
}

/** Board files side by side (the picture of each, tall as in the game: 16 bands, top to bottom) with their names. */
export function AdboardFiles({ names, fill }: { names: string[]; fill?: boolean }) {
  if (!fill) {
    return (
      <div className="flex flex-wrap gap-4">
        {names.map((name) => (
          <div key={name} className="flex w-[200px] max-w-full flex-col items-start gap-2">
            <Link
              to={`/adboards/${encodeURIComponent(name)}`}
              title={name}
              className="max-w-full truncate text-sm font-medium underline-offset-4 hover:underline focus-visible:underline"
            >
              {name}
            </Link>
            <AdboardImage name={name} size={400} alt={name} className="aspect-[1/2] w-[200px] max-w-full rounded border object-cover" />
          </div>
        ))}
      </div>
    );
  }
  return (
    <div className="@container-size flex h-full min-h-48 gap-4 overflow-x-auto">
      {names.map((name) => (
        <div key={name} className="flex w-[min(max(14rem,50cqh),100cqw)] shrink-0 flex-col items-start gap-2">
          <Link to={adboardPath(name)} className="max-w-full shrink-0 text-sm font-medium wrap-anywhere underline-offset-4 hover:underline focus-visible:underline">
            {name}
          </Link>
          <div className="@container-size min-h-0 w-full flex-1">
            <AdboardImage name={name} className="aspect-[1/2] h-[min(100cqh,200cqw)] w-auto rounded border object-contain" />
          </div>
        </div>
      ))}
    </div>
  );
}

/** A picture of the team's crowd: 'flag0'-'flag3' (the big flags) or 'banner' (the big banner of the stands). */
export function CrowdImage({ team, part, size, className }: { team: number; part: string; size?: number; className?: string }) {
  return (
    <GameImage
      url={`/api/image/crowd/${team}/${part}${size ? `?size=${size}` : ""}`}
      alt=""
      className={className}
      fallback={<ImageOff className="size-1/3" />}
    />
  );
}

export function KitImage({
  team,
  type,
  part,
  size,
  className,
}: {
  team: number;
  type: number;
  part: "jersey" | "shorts";
  size?: number;
  className?: string;
}) {
  return (
    <GameImage
      url={`/api/image/kit/${team}/${type}/${part}${size ? `?size=${size}` : ""}`}
      alt=""
      className={className}
      fallback={<ImageOff className="size-1/3" />}
    />
  );
}

export function ColorDot({
  rgb,
  className,
}: {
  rgb: (number | null)[] | null | undefined;
  className?: string;
}) {
  if (!rgb || rgb.some((v) => v === null)) return null;
  return (
    <span
      className={cn("inline-block size-4 rounded-full border", className)}
      style={{ background: `rgb(${rgb.join(",")})` }}
      title={`RGB ${rgb.join(", ")}`}
    />
  );
}

/** A boot, glove or ball of the game (`kind` = its list), drawn from its files. */
export function EquipmentImage({
  kind,
  code,
  size,
  className,
  alt = "",
  zoomLabel,
}: {
  kind: string;
  code: number;
  size?: number;
  className?: string;
  alt?: string;
  zoomLabel?: string;
}) {
  return (
    <GameImage
      url={`/api/image/equipment/${kind}/${code}${size ? `?size=${size}` : ""}`}
      alt={alt}
      zoomLabel={zoomLabel}
      className={className}
      fallback={<ImageOff className="size-1/2" />}
    />
  );
}
