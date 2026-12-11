# Code Smell Catalog

A code smell is a visible symptom that may point to a deeper design, maintenance, or testing problem; it is not proof of a defect. Judge it in context and prioritize recurring smells that make changes harder or less safe. The **strong** and **weak** labels below describe how directly a symptom usually signals a problem, not its severity or a rule that must always be followed. [1][2][8]

## Architecture and modules

### Strong smells

| Smell | Concise description |
|---|---|
| Big Ball of Mud | A system has no clear, coherent architecture; responsibilities and dependencies have accumulated ad hoc. |
| Cyclic dependency | Modules depend on one another directly or through a cycle, making them harder to change, test, or reuse independently. |
| Hub-like modularization | One module has an unusually large number of incoming and outgoing dependencies, making it a coupling hotspot. |
| Broken modularization | A responsibility and its related data or behavior are split across modules that must change together. |
| Scattered functionality | One feature or responsibility is implemented across many modules instead of being localized. |

### Weak smells

| Smell | Concise description |
|---|---|
| Insufficient modularization | A module combines separable responsibilities that could be isolated to reduce complexity or coupling. |
| Unstable dependency | A relatively stable module depends on a less stable one, so changes in the latter can force changes in the former. |
| Unclear or layered architecture | Dependencies or responsibilities do not follow the system's intended architectural boundaries. Confirm against the intended design; some systems intentionally use a flatter structure. |

## Classes and object-oriented design

### Strong smells

| Smell | Concise description |
|---|---|
| Large class (God Object) | A class owns too many responsibilities or too much unrelated behavior. |
| Divergent change | One class is repeatedly changed for different, unrelated reasons. |
| Shotgun surgery | One coherent change repeatedly requires edits across many classes or modules. |
| Feature envy | A method relies more on another object's data or behavior than on its own class's. |
| Inappropriate intimacy (Insider Trading) | Classes depend heavily on each other's internals rather than a stable public interface. |
| Data clump | The same group of values repeatedly travels together and may represent a missing domain concept. |
| Broken hierarchy (Refused Bequest) | A subtype does not honor its supertype's contract or is not meaningfully substitutable for it. |
| Duplicate abstraction | Multiple abstractions represent the same concept or behavior without a meaningful distinction. |
| Cyclic hierarchy | A type hierarchy or its references create a cycle between a supertype and one of its subtypes. |

### Weak smells

| Smell | Concise description |
|---|---|
| Data class | A class mainly stores data and exposes accessors, with behavior that may belong with that data elsewhere. |
| Primitive obsession (Missing Abstraction) | Domain concepts or constrained values are represented by raw primitives or strings instead of suitable types. |
| Multifaceted abstraction | One abstraction combines several concepts or responsibilities that could be separated. |
| Deficient encapsulation | Members are more visible than their actual clients require. |
| Unexploited polymorphism | Repeated type checks or downcasts select behavior that could belong in the type hierarchy or another abstraction. |
| Unfactored hierarchy | Related types duplicate behavior that could be factored into an appropriate shared abstraction. |
| Parallel inheritance hierarchies | Adding a subtype in one hierarchy repeatedly requires a corresponding subtype in another. |
| Middle Man (Poltergeist) | A class mostly forwards calls or coordinates other objects without owning meaningful behavior. |
| Temporary field | An instance field is meaningful only in certain execution paths or phases of an object's life. |
| Message chain | A client navigates through a sequence of objects to reach a distant collaborator, coupling it to the path. |
| Repeated switch | Similar type-based conditionals recur in multiple places and must be kept synchronized. |
| Unnecessary or speculative abstraction | An abstraction or generalization adds complexity without a demonstrated use or distinct responsibility. |

## Functions and implementation

### Strong smells

| Smell | Concise description |
|---|---|
| Duplicated code | The same or nearly the same logic is maintained in multiple places. |
| Long function | A function combines multiple steps or responsibilities, obscuring its intent and making changes risky. |
| Long parameter list | A function takes so many parameters that its purpose or valid combinations are hard to understand. |
| Callback hell (Pyramid of Doom) | Deeply nested callbacks obscure control flow and error handling. |
| Dead or unreachable code | Code cannot be reached or is no longer used and can be removed safely. |

### Weak smells

| Smell | Concise description |
|---|---|
| Magic number or literal | An unexplained literal obscures meaning or duplicates a value that should have a name or source. |
| Global or mutable shared state | Behavior depends on widely accessible state that can change from multiple places. |
| Excessive nesting | Deeply nested branches or loops make the main execution path difficult to follow. |
| Misleading or stale comment | A comment contradicts the code, repeats the obvious, or describes behavior that has since changed. |
| Mysterious name | A name does not communicate the role or meaning of the code element. |
| Misuse-prone API | Callers repeatedly use an API incorrectly or must remember hidden constraints to use it safely. |
| Improper localization of literals | User-facing text or region-dependent values are embedded in code instead of using the application's localization or configuration mechanism. |

## Tests

### Strong smells

| Smell | Concise description |
|---|---|
| Missing assertion (Empty or Unknown Test) | A test has no meaningful verification, so it can pass without checking the expected behavior. |
| Flaky test | The same test produces different outcomes without relevant code changes, often due to timing, shared state, or external dependencies. |
| Test-order dependence | A test passes only after another test has run or changes shared state used by other tests. |
| Conditional test logic | Branches or loops in a test make it unclear which behavior and assertions are actually exercised. |
| Eager test | One test verifies multiple behaviors or invokes multiple unrelated production operations, making failures hard to localize. |
| General fixture | Shared setup creates objects or state that a test does not use, obscuring its needs and increasing maintenance. |
| Mystery guest | A test depends on an external file, database, service, or other resource whose setup is not explicit in the test. |

### Weak smells

| Smell | Concise description |
|---|---|
| Assertion roulette | A test has several assertions without messages or structure that make a failure easy to identify. |
| Magic number test | An unexplained literal in test data or an assertion obscures what is being verified. |
| Sensitive equality | A test compares presentation details, such as `toString()` output, when those details are not part of the contract. |
| Lazy test | Several tests verify the same behavior without a clear distinction in the cases they cover. |
| Duplicate assertion | Assertions repeat the same check without adding a distinct guarantee. |
| Manual exception handling | A test catches an expected exception manually when the test framework provides a clearer assertion. |
| Slow test | A test or suite takes long enough to discourage frequent runs or delay feedback. Check whether the time is necessary for the behavior under test. |
| Test-code duplication | Test setup or assertions repeat across cases and risk drifting out of sync. |

## How to use the strength labels

- **Strong** means the symptom commonly indicates a concrete maintenance, coupling, or test-feedback problem when it is recurring. Verify its impact before refactoring.
- **Weak** means the symptom is a prompt for investigation; it may be appropriate in context. A short function, data-only type, comment, or repeated test assertion is not automatically a problem.
- Prioritize observed costs: difficult changes, fragile behavior, unclear ownership, or slow and unreliable feedback. A smell catalog is a diagnostic aid, not a checklist or a substitute for design judgment. [1][8]

## Sources

1. Martin Fowler, [“CodeSmell”](https://martinfowler.com/bliki/CodeSmell.html) and *[Refactoring: Improving the Design of Existing Code](https://learning.oreilly.com/library/view/refactoring-improving-the/9780134757681/ch05.xhtml)*, “Bad Smells in Code.”
2. Refactoring.Guru, [Code Smells](https://refactoring.guru/refactoring/smells).
3. Girish Suryanarayana, Ganesh Samarthyam, and Tushar Sharma, *[Refactoring for Software Design Smells](https://learning.oreilly.com/library/view/refactoring-for-software/9780128013977/)*. A structured catalog of design smells across abstraction, encapsulation, modularization, and hierarchy.
4. N. Moha et al., [“A taxonomy and an initial empirical study of bad smells in code”](https://ieeexplore.ieee.org/document/1235447), IEEE, 2006.
5. Gerard Meszaros, *[xUnit Test Patterns: Refactoring Test Code](https://www.pearson.com/en-us/subject-catalog/p/xunit-test-patterns-refactoring-test-code/P200000003247/9780131495050)*. A catalog of test smells and test refactorings.
6. G. van Deursen et al., [“Refactoring Test Code”](https://ir.cwi.nl/pub/4324), 2001.
7. Google Testing Blog, [“Test Flakiness — One of the main challenges of automated testing”](https://testing.googleblog.com/2020/12/test-flakiness-one-of-main-challenges.html), 2020.
8. F. Palomba et al., [“On the diffuseness and the impact on maintainability of code smells: a large scale empirical investigation”](https://link.springer.com/article/10.1007/s10664-017-9535-z), *Empirical Software Engineering*, 2018. Empirical findings support treating smell impact as context-dependent rather than assuming every instance is equally harmful.
9. Sonar, [Understanding Code Smells](https://www.sonarsource.com/resources/library/code-smells/).
