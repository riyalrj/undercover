import Markdown from "react-markdown";
import { listRecipes, useApi } from "./api";
import { Diff } from "./Diff";
import { Fact } from "./Fact";
import { moment } from "./format";
import { Loading } from "./Loading";
import { Mark } from "./Mark";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";
import type { Recipe } from "./types";

function RecipeMark({ current }: Readonly<{ current: boolean }>) {
  return (
    <Mark color={current ? "current" : "replaced"}>
      {current ? "Current" : "Replaced"}
    </Mark>
  );
}

/** Every version of the improver's recipe, newest first. */
export function RecipesTable({ recipes }: Readonly<{ recipes: Recipe[] }>) {
  return (
    <div className="panel table-panel">
      <table className="rows">
        <thead>
          <tr>
            <th scope="col">Recipe</th>
            <th scope="col">Status</th>
            <th scope="col">Reason</th>
            <th scope="col">Approved by</th>
          </tr>
        </thead>
        <tbody>
          {recipes.map((recipe) => (
            <tr key={recipe.version}>
              <th scope="row">
                <a href={`#/recipes/${String(recipe.version)}`}>
                  Recipe version {recipe.version}
                </a>
                <span className="note when">{moment(recipe.created_at)}</span>
              </th>
              <td data-label="Status">
                <RecipeMark current={recipe.current} />
              </td>
              <td className="summary">{recipe.reason}</td>
              <td className="when" data-label="Approved by">
                {recipe.approved_by}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RecipeInFull({ recipe }: Readonly<{ recipe: Recipe }>) {
  const { version, approved_by, changes } = recipe;
  return (
    <>
      <section className="panel" aria-label="About this recipe">
        <dl className="facts">
          <Fact name="Reason" value={recipe.reason} />
          <Fact name="Status" value={<RecipeMark current={recipe.current} />} />
          <Fact name="Proposed by" value={recipe.proposed_by} />
          {approved_by && <Fact name="Approved by" value={approved_by} />}
          <Fact name="Made" value={moment(recipe.created_at)} />
        </dl>
      </section>
      {version > 1 && (
        <section className="panel" aria-label="What it changed">
          <h2>What it changed from recipe version {version - 1}</h2>
          <Diff lines={changes} />
        </section>
      )}
      <h2>The whole recipe</h2>
      <article className="panel prose">
        <Markdown>{recipe.recipe}</Markdown>
      </article>
    </>
  );
}

/** One version of the recipe, with what it changed from the one before. */
export function RecipePage({ id }: Readonly<{ id: string }>) {
  const { data: recipes, error } = useApi(listRecipes);
  const recipe = recipes?.find(({ version }) => String(version) === id);
  const missing =
    recipes && !recipe ? `There is no recipe version ${id}.` : null;
  return (
    <>
      <title>{`Recipe version ${id} | UnderCover`}</title>
      <PageHeader
        title={`Recipe version ${id}`}
        back={["#/improvement", "All recipes"]}
      >
        The steps that the improver follows in a round.
      </PageHeader>
      <Problem message={error ?? missing} />
      {!recipes && !error && <Loading />}
      {recipe && <RecipeInFull recipe={recipe} />}
    </>
  );
}
