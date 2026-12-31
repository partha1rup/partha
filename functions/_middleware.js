/* Cloudflare Pages: a .partha URL opens as a rendered page, exactly like
   .html. The file itself stays pure, readable Partha code. */
import { runPartha } from "../js/partha.js";

export async function onRequest(context) {
  const url = new URL(context.request.url);
  if (!url.pathname.toLowerCase().endsWith(".partha")) {
    return context.next();
  }
  const response = await context.next();
  const source = await response.text();
  if (source.trimStart().toLowerCase().startsWith("<!doctype")) {
    return new Response(source, {
      headers: { "content-type": "text/html; charset=utf-8" }
    });
  }
  const result = runPartha(source);
  return new Response(result.html, {
    headers: { "content-type": "text/html; charset=utf-8" }
  });
}
