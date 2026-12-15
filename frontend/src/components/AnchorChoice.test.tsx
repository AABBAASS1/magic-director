import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AnchorChoice } from "./AnchorChoice";

const png = () => new File([new Uint8Array(10)], "me.png", { type: "image/png" });

describe("AnchorChoice", () => {
  it("makes the generated anchor the default and the upload a quiet option", () => {
    render(<AnchorChoice onUpload={vi.fn()} />);
    expect(screen.getByText(/generated first frame for 5 credits/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Use my own photo (free)")).toBeInTheDocument();
  });

  it("names the forecast's anchor price, and falls back to 5 without one", () => {
    const { rerender } = render(<AnchorChoice onUpload={vi.fn()} credits={8} />);
    expect(screen.getByText(/generated first frame for 8 credits/i)).toBeInTheDocument();
    rerender(<AnchorChoice onUpload={vi.fn()} credits={undefined} />);
    expect(screen.getByText(/generated first frame for 5 credits/i)).toBeInTheDocument();
  });

  it("sends a PNG or JPEG", async () => {
    const onUpload = vi.fn(async () => {});
    render(<AnchorChoice onUpload={onUpload} />);
    await userEvent.setup().upload(screen.getByLabelText("Use my own photo (free)"), png());
    expect(onUpload).toHaveBeenCalledTimes(1);
  });

  it("rejects a GIF before sending it", async () => {
    const onUpload = vi.fn(async () => {});
    render(<AnchorChoice onUpload={onUpload} />);
    const gif = new File([new Uint8Array(10)], "x.gif", { type: "image/gif" });
    await userEvent.setup({ applyAccept: false }).upload(
      screen.getByLabelText("Use my own photo (free)"),
      gif,
    );
    expect(onUpload).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("PNG or JPEG");
  });

  it("rejects a file over 10 MB before sending it", async () => {
    const onUpload = vi.fn(async () => {});
    render(<AnchorChoice onUpload={onUpload} />);
    const big = new File([new Uint8Array(10 * 1024 * 1024 + 1)], "big.jpg", { type: "image/jpeg" });
    await userEvent.setup().upload(screen.getByLabelText("Use my own photo (free)"), big);
    expect(onUpload).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("10 MB");
  });

  it("shows the server's message when the upload is refused", async () => {
    const onUpload = vi.fn(async () => {
      throw new Error("That file is not a real image.");
    });
    render(<AnchorChoice onUpload={onUpload} />);
    await userEvent.setup().upload(screen.getByLabelText("Use my own photo (free)"), png());
    expect(await screen.findByRole("alert")).toHaveTextContent("That file is not a real image.");
  });
});
