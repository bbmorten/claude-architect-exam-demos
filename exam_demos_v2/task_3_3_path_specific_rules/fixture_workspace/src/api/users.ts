// Placeholder API route — content not important for the demo.
import { z } from "zod";

const Params = z.object({ id: z.string().uuid() });

export async function GET(req: Request) {
  const { id } = Params.parse({ id: new URL(req.url).searchParams.get("id") });
  return Response.json({ id, name: "placeholder" });
}
