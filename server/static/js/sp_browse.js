// The Browse screen (everyone signed in, viewers too): look inside a SharePoint
// library or a OneDrive, and read the text of a presentation's slides. It reads
// and changes nothing here, so there is no Undo on this screen.
//
// Names, paths and addresses come from SharePoint, so every one goes through
// textContent. See the note at the top of dom.js.
//
// app.js does not know this screen. The line at the foot of the file starts it
// just before the sidebar is built (Nav.init), which is when a screen has to
// have un-hidden its section.
const SpBrowse = {
  // The text of the presentation showing in the Slide text card, for Copy text.
  slideText: "",

  async init( me ) {
    Dom.show( Dom.get( "sp-browse-panel" ) , true );
    Dom.onSubmit( Dom.get( "sp-find-form" ) , this.onList.bind( this ) );
    Dom.onPress( Dom.get( "sp-curl-button" ) , this.onCurl.bind( this ) );
    Dom.onPress( Dom.get( "sp-slides-copy" ) , this.onCopySlides.bind( this ) );
    Dom.get( "sp-slides-close" ).addEventListener( "click" , () => Dom.show( Dom.get( "sp-slides-card" ) , false ) );
    // The accounts and remotes may have changed on the other screens.
    window.addEventListener( "nav" , () => {
      if ( Nav.current() === "sp-browse" ) this.fillChoices();
    } );
    await this.fillChoices();
  },

  // What the form asks for, without the empty fields.
  params() {
    const params = { target: Dom.get( "sp-target" ).value.trim() };
    const account = Dom.get( "sp-account" ).value;
    const ext = Dom.get( "sp-ext" ).value.trim();
    if ( account !== "" ) params.account = account;
    if ( Dom.get( "sp-recursive" ).checked ) params.recursive = "true";
    if ( ext !== "" ) params.ext = ext;
    return params;
  },

  // A query string with every value encoded, so it also serves the curl line.
  query( params ) {
    const encode = ( value ) => encodeURIComponent( value ).replace( /[!'()*]/g , ( mark ) => "%" + mark.charCodeAt( 0 ).toString( 16 ).toUpperCase() );
    return Object.entries( params )
      .filter( ( entry ) => entry[ 1 ] !== undefined && entry[ 1 ] !== "" )
      .map( ( entry ) => encode( entry[ 0 ] ) + "=" + encode( String( entry[ 1 ] ) ) )
      .join( "&" );
  },

  // Only an https address is made a link: the text came from elsewhere.
  safeUrl( value ) {
    return typeof value === "string" && value.startsWith( "https://" ) ? value : "";
  },

  humanSize( bytes ) {
    const units = I18n.get( "sharepoint.size_units" ).split( "," );
    let value = Number( bytes ) || 0;
    let index = 0;
    while ( value >= 1024 && index < units.length - 1 ) {
      value /= 1024;
      index += 1;
    }
    const digits = index > 0 && value < 10 ? 1 : 0;
    return value.toLocaleString( undefined , { maximumFractionDigits: digits } ) + " " + units[ index ];
  },

  // The accounts for the select and the remotes for the badges. Both are
  // fetched first and swapped in whole, so nothing is empty in between.
  async fillChoices() {
    try {
      const [ accounts , remotes ] = await Promise.all( [
        Api.request( "/api/sp/accounts?limit=1000" ),
        Api.request( "/api/sp/remotes?limit=1000" ),
      ] );
      const select = Dom.get( "sp-account" );
      const chosen = select.value;
      Dom.swap( select , Dom.el( "option" , { text: I18n.get( "sharepoint.account_auto" ) , attrs: { value: "" } } ) ,
        ...accounts.accounts.map( ( account ) => Dom.el( "option" , { text: account.name , attrs: { value: account.name } } ) ) );
      if ( Array.from( select.options ).some( ( option ) => option.value === chosen ) ) select.value = chosen;

      Dom.swap( Dom.get( "sp-remote-badges" ) , ...remotes.remotes.map( ( remote ) => Dom.el( "button" , {
        class: "badge text-bg-secondary border-0",
        text: remote.name,
        attrs: { type: "button" , title: I18n.get( "sharepoint.remote_use" ).replace( "{name}" , () => remote.name ) , "data-no-track": "" },
        on: { click: () => {
          Dom.get( "sp-target" ).value = remote.name;
          Dom.get( "sp-target" ).focus( { preventScroll: true } );
        } },
      } ) ) );
      Dom.show( Dom.get( "sp-remotes-box" ) , remotes.remotes.length > 0 );
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  async onList( event ) {
    event.preventDefault();
    await this.list( this.params() );
  },

  // Pages are fetched until the list ends or maxItems is reached: the tree
  // holds a folder's whole contents, so there is no Load more.
  maxItems: 5000,

  // Every page of one listing, and its first reply for the target.
  async fetchAll( params ) {
    const items = [];
    let first = null;
    let offset = 0;
    for ( ;; ) {
      const page = await Api.request( "/api/sp/items?" + this.query( Object.assign( {} , params , { limit: 1000 } , offset ? { offset: offset } : {} ) ) );
      first = first || page;
      items.push( ...page.items );
      if ( page.next == null || items.length >= this.maxItems ) return { first: first , items: items , more: page.next != null };
      offset = page.next;
    }
  },

  // The tree is made on the first listing, when its section is showing, so
  // it can measure itself.
  tree() {
    if ( this.wb ) return this.wb;
    const element = Dom.get( "sp-tree" );
    Dom.show( element , true );
    const columns = [
      { id: "*" , title: I18n.get( "sharepoint.table_name" ) , width: "*" , minWidth: "220px" , sortable: true },
      { id: "size" , title: I18n.get( "sharepoint.table_size" ) , width: "90px" , classes: "wb-helper-end" , sortable: true },
      { id: "modified" , title: I18n.get( "sharepoint.table_modified" ) , width: "130px" , sortable: true },
      { id: "open" , title: I18n.get( "sharepoint.table_open" ) , width: "60px" , classes: "wb-helper-center" , resizable: false },
      { id: "actions" , title: I18n.get( "sharepoint.table_actions" ) , width: "110px" , resizable: false },
    ];
    const widths = this.savedWidths();
    columns.forEach( ( column ) => {
      if ( widths[ column.id ] ) column.customWidthPx = widths[ column.id ];
    } );
    this.wb = new mar10.Wunderbaum( {
      element: element,
      id: "sp-tree",
      header: true,
      columnsResizable: true,
      columnsSortable: false,
      sortFoldersFirst: ( node ) => Boolean( node.data.dir ),
      iconMap: "bootstrap",
      rowHeightPx: 30,
      // A folder not yet opened is still just a folder, not the link icon
      // Wunderbaum gives it.
      icon: ( event ) => event.node.lazy && !event.node.expanded ? "bi bi-folder2" : undefined,
      source: [],
      strings: { loading: I18n.get( "sharepoint.folder_loading" ) , noData: I18n.get( "sharepoint.files_empty" ) },
      columns: columns,
      buttonClick: ( event ) => {
        if ( event.command === "sort" ) this.sortBy( event.info.colId );
      },
      lazyLoad: ( event ) => this.loadFolder( event.node.data.item ),
      render: ( event ) => this.renderRow( event ),
      dblclick: ( event ) => this.openNode( event.node ),
      keydown: ( event ) => {
        const key = event.event;
        if ( event.node && ( key.key === "ContextMenu" || ( key.shiftKey && key.key === "F10" ) ) ) {
          // Stops the browser's own contextmenu event that would follow.
          key.preventDefault();
          const row = element.querySelector( "div.wb-row.wb-active" ) || element;
          const box = row.getBoundingClientRect();
          this.showMenu( event.node , box.left + 24 , box.bottom );
          return false;
        }
        if ( event.eventName !== "Enter" || !this.isPresentation( event.node.data.item || {} ) ) return;
        this.openNode( event.node );
        return false;
      },
    } );
    // A right-click on a row opens its menu. The menu key and Shift+F10 can
    // arrive here instead of keydown, aimed at the tree rather than a row:
    // then the active row's menu opens under it.
    element.addEventListener( "contextmenu" , ( event ) => {
      const onRow = event.target.closest( "div.wb-row" );
      const node = onRow ? mar10.Wunderbaum.getNode( event ) : this.wb.getActiveNode();
      if ( !node || ( !onRow && event.target.closest( "div.wb-header" ) ) ) return;
      event.preventDefault();
      if ( onRow ) {
        node.setActive();
        this.showMenu( node , event.clientX , event.clientY );
        return;
      }
      const row = element.querySelector( "div.wb-row.wb-active" ) || element;
      const box = row.getBoundingClientRect();
      this.showMenu( node , box.left + 24 , box.bottom );
    } );
    // Wunderbaum says nothing when a column is dragged wider, so the widths
    // are saved whenever a press inside the tree ends.
    element.addEventListener( "pointerup" , () => setTimeout( () => this.saveWidths() ) );
    return this.wb;
  },

  // Column widths dragged by hand, kept in this browser.
  widthsKey: "sp-tree-widths",

  savedWidths() {
    try {
      const saved = JSON.parse( localStorage.getItem( this.widthsKey ) || "{}" );
      return saved && typeof saved === "object" ? saved : {};
    } catch ( error ) {
      localStorage.removeItem( this.widthsKey );
      return {};
    }
  },

  saveWidths() {
    if ( !this.wb ) return;
    const widths = {};
    this.wb.columns.forEach( ( column ) => {
      if ( column.customWidthPx ) widths[ column.id ] = Math.round( column.customWidthPx );
    } );
    try {
      localStorage.setItem( this.widthsKey , JSON.stringify( widths ) );
    } catch ( error ) {
      // Storage is full or blocked: the widths last until the page closes.
    }
  },

  // The column and order the tree is sorted by, or null for the listing's
  // own order.
  sorted: null,

  // What a column sorts on, for a node (title, data) or a plain node object.
  sortValue( colId , item , title ) {
    if ( colId === "size" ) return item ? Number( item.size ) || 0 : 0;
    if ( colId === "modified" ) return item && item.modified ? item.modified : "";
    return String( title || "" ).toLowerCase();
  },

  // A header's sort button: ascending, descending, then the listing's order.
  // Wunderbaum turns the column's icon; seq is each row's place in the listing.
  sortBy( colId ) {
    const column = this.wb.columns.find( ( col ) => col.id === colId );
    const next = { asc: "desc" , desc: undefined }[ column.sortOrder ] || ( column.sortOrder ? undefined : "asc" );
    this.wb.sort( {
      colId: colId,
      order: next,
      updateColInfo: true,
      key: next ? ( node ) => this.sortValue( colId , node.data.item , node.title ) : ( node ) => node.data.seq || 0,
    } );
    this.sorted = next ? { colId: colId , order: next } : null;
  },

  // A folder's children as they arrive, in the tree's current order.
  sortPlain( nodes ) {
    if ( !this.sorted ) return nodes;
    const { colId , order } = this.sorted;
    const sign = order === "desc" ? -1 : 1;
    return nodes.slice().sort( ( a , b ) => {
      if ( Boolean( a.dir ) !== Boolean( b.dir ) ) return a.dir ? -1 : 1;
      const x = this.sortValue( colId , a.item , a.title );
      const y = this.sortValue( colId , b.item , b.title );
      return x === y ? 0 : ( x > y ? sign : -sign );
    } );
  },

  // The right-click menu for a row: what can be done with that file or folder.
  // Folders the listing only implied (no item) get what their path allows.
  showMenu( node , x , y ) {
    const item = node.data.item;
    const name = node.title;
    const path = item ? item.path : node.tooltip || "";
    const link = item ? this.safeUrl( item.web_url ) : "";
    const isFolder = Boolean( node.data.dir );
    const api = item ? this.apiUrlFor( item ) : "";
    const desktop = item ? this.desktopFor( item ) : null;
    const t = ( key ) => I18n.get( "sharepoint." + key );
    const items = [
      link !== "" && { icon: "bi-box-arrow-up-right" , text: t( "menu_open" ) , run: () => window.open( link , "_blank" , "noopener,noreferrer" ) },
      desktop && { icon: desktop.icon , text: t( "menu_open_desktop" ).replace( "{app}" , () => desktop.app ) , run: () => this.openDesktop( desktop.url ) },
      item && this.isPresentation( item ) && { icon: "bi-file-earmark-slides" , text: t( "menu_slides" ) , run: () => this.onSlides( item ) },
      isFolder && { icon: node.expanded ? "bi-folder2" : "bi-folder2-open" , text: t( node.expanded ? "menu_collapse" : "menu_expand" ) , run: () => node.setExpanded( !node.expanded ) },
      isFolder && link !== "" && { icon: "bi-arrow-return-right" , text: t( "menu_browse" ) , run: () => this.browseInto( item ) },
      isFolder && node.lazy && Array.isArray( node.children ) && { icon: "bi-arrow-clockwise" , text: t( "menu_reload" ) , run: () => this.reloadFolder( node ) },
      "divider",
      link !== "" && { icon: "bi-link-45deg" , text: t( "menu_copy_link" ) , run: () => this.copy( link ) },
      path !== "" && { icon: "bi-signpost" , text: t( "menu_copy_path" ) , run: () => this.copy( path ) },
      { icon: "bi-input-cursor-text" , text: t( "menu_copy_name" ) , run: () => this.copy( name ) },
      api !== "" && { icon: "bi-braces" , text: t( "menu_copy_api" ) , run: () => this.copy( api ) },
      api !== "" && { icon: "bi-terminal" , text: t( "menu_copy_curl" ) , run: () => this.copy( this.curlTemplate( api ) ) },
    ].filter( Boolean );
    // No divider at the top when the first group is empty.
    if ( items[ 0 ] === "divider" ) items.shift();
    Dom.contextMenu( x , y , items , {
      label: t( "menu_label" ).replace( "{name}" , () => name ),
      returnFocus: this.wb.element,
    } );
  },

  // The Office desktop apps, by the file types they open. Each registers a
  // link scheme (ms-word: and so on); "ofe|u|" asks it to open the file at
  // that address for editing, signed in as whoever the app is signed in as.
  desktopApps: [
    { scheme: "ms-word" , app: "Word" , icon: "bi-file-earmark-word" , exts: [ "doc" , "docx" , "docm" , "dot" , "dotx" , "dotm" , "rtf" , "odt" ] },
    { scheme: "ms-excel" , app: "Excel" , icon: "bi-file-earmark-excel" , exts: [ "xls" , "xlsx" , "xlsm" , "xlsb" , "xlt" , "xltx" , "xltm" , "csv" , "ods" ] },
    { scheme: "ms-powerpoint" , app: "PowerPoint" , icon: "bi-file-earmark-ppt" , exts: [ "ppt" , "pptx" , "pptm" , "pps" , "ppsx" , "ppsm" , "pot" , "potx" , "potm" , "odp" ] },
    { scheme: "ms-visio" , app: "Visio" , icon: "bi-diagram-3" , exts: [ "vsd" , "vsdx" , "vsdm" , "vss" , "vssx" , "vst" , "vstx" ] , windowsOnly: true },
  ],

  // The desktop app for a file and the link that opens it there, or null.
  // It needs the file's plain address: the Doc.aspx link opens in a browser.
  desktopFor( item ) {
    const address = this.safeUrl( item.file_url );
    if ( item.folder || address === "" ) return null;
    const ext = ( item.name || "" ).split( "." ).pop().toLowerCase();
    // Visio has no Mac or mobile app, so it is offered on Windows only.
    const windows = /Windows/.test( navigator.userAgent );
    const app = this.desktopApps.find( ( entry ) => entry.exts.includes( ext ) && ( windows || !entry.windowsOnly ) );
    return app ? { app: app.app , icon: app.icon , url: app.scheme + ":ofe|u|" + address } : null;
  },

  // Handing a link scheme to the operating system leaves the page where it is.
  // Where no app has the scheme, nothing happens, so a hint says what to check.
  openDesktop( url ) {
    let left = false;
    const onBlur = () => { left = true; };
    window.addEventListener( "blur" , onBlur , { once: true } );
    window.location.href = url;
    setTimeout( () => {
      window.removeEventListener( "blur" , onBlur );
      if ( !left && document.hasFocus() ) Dom.toast( I18n.get( "sharepoint.desktop_hint" ) , "ok" );
    } , 1500 );
  },

  // Makes a folder the listing's root, as if its address were typed in.
  async browseInto( item ) {
    Dom.get( "sp-target" ).value = item.web_url;
    if ( item.account ) {
      const select = Dom.get( "sp-account" );
      if ( Array.from( select.options ).some( ( option ) => option.value === item.account ) ) select.value = item.account;
    }
    await this.list( this.params() );
  },

  // Fetches an opened folder's contents again.
  async reloadFolder( node ) {
    node.resetLazy();
    await node.setExpanded( true );
  },

  // This server's API address for one item: a presentation's slide text, or
  // anything else's listing (a folder's contents, a file's own details). The
  // query names match the sp_read_pptx and sp_list_items MCP tools' arguments,
  // so an agent can use either door.
  apiUrlFor( item ) {
    if ( this.isPresentation( item ) && item.drive_id && item.item_id ) {
      return window.location.origin + "/api/sp/pptx?" + this.query( { drive_id: item.drive_id , item_id: item.item_id , account: item.account } );
    }
    const link = this.safeUrl( item.web_url );
    return link === "" ? "" : window.location.origin + "/api/sp/items?" + this.query( { target: link , account: item.account } );
  },

  // The curl line that lists params, as the form's curl button gives it.
  curlFor( params ) {
    return this.curlTemplate( window.location.origin + "/api/sp/items?" + this.query( params ) );
  },

  curlTemplate( url ) {
    return I18n.get( "sharepoint.curl_template" ).replace( "{url}" , () => url );
  },

  // The clipboard where the browser allows it. Over plain http there is no
  // clipboard API, so the text is copied from a field made for the moment.
  async copy( text ) {
    let copied = false;
    try {
      await navigator.clipboard.writeText( text );
      copied = true;
    } catch ( error ) {
      const field = Dom.el( "textarea" , { class: "visually-hidden" , attrs: { readonly: "" , "aria-hidden": "true" } } );
      field.value = text;
      document.body.appendChild( field );
      field.select();
      try {
        copied = document.execCommand( "copy" );
      } catch ( ignored ) {
        copied = false;
      }
      field.remove();
    }
    Dom.toast( I18n.get( copied ? "ui.copied" : "sharepoint.menu_copy_failed" ) , copied ? "ok" : "error" );
    return copied;
  },

  // A presentation's slides, from a double-click or Enter on its row.
  openNode( node ) {
    const item = node && node.data.item;
    if ( item && this.isPresentation( item ) ) this.onSlides( item );
  },

  // The contents of a folder opened in the tree, with the form's file types.
  async loadFolder( item ) {
    const params = { target: item.web_url , account: item.account };
    const ext = Dom.get( "sp-ext" ).value.trim();
    if ( ext !== "" ) params.ext = ext;
    const result = await this.fetchAll( params );
    return this.sortPlain( result.items.map( ( child , index ) => this.node( child , index ) ) );
  },

  // One item as a tree node. Its data rides along in data.item for the
  // columns; the title is set with textContent by Wunderbaum.
  // seq is its place in the listing, for going back to that order.
  node( item , seq ) {
    const node = { title: item.name , item: item , tooltip: item.path , seq: seq || 0 };
    if ( item.folder ) {
      node.folder = true;
      node.dir = true;
      if ( this.safeUrl( item.web_url ) !== "" ) node.lazy = true;
      else node.children = [];
    } else if ( this.isPresentation( item ) ) {
      node.icon = "bi bi-file-earmark-slides";
    }
    return node;
  },

  // A listing of everything below the target comes back flat, with paths.
  // It is folded into folders here, so it reads as the tree it is. Folders
  // the listing left out (file types were asked for) are made from the paths.
  nest( items , rootPath ) {
    const base = ( rootPath || "" ).replace( /\/+$/ , "" ) + "/";
    const top = [];
    const folders = new Map();
    const folderFor = ( path ) => {
      if ( path === "" ) return top;
      if ( !folders.has( path ) ) {
        const cut = path.lastIndexOf( "/" );
        const node = { title: path.slice( cut + 1 ) , folder: true , dir: true , children: [] , tooltip: path , seq: folders.size };
        folders.set( path , node );
        folderFor( cut < 0 ? "" : path.slice( 0 , cut ) ).push( node );
      }
      return folders.get( path ).children;
    };
    items.forEach( ( item , index ) => {
      const path = item.path.startsWith( base ) ? item.path.slice( base.length ) : item.name;
      const cut = path.lastIndexOf( "/" );
      const parent = folderFor( cut < 0 ? "" : path.slice( 0 , cut ) );
      if ( item.folder ) {
        folderFor( path );
        Object.assign( folders.get( path ) , { title: item.name , item: item , tooltip: item.path } );
      } else {
        parent.push( this.node( item , index ) );
      }
    } );
    return top;
  },

  async list( params ) {
    let result;
    try {
      result = await this.fetchAll( params );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    const target = result.first.target;
    const nodes = params.recursive === "true"
      ? this.nest( result.items , target.path )
      : result.items.map( ( item , index ) => this.node( item , index ) );
    const tree = this.tree();
    await tree.load( nodes );
    // A new listing keeps the order the reader chose.
    if ( this.sorted ) {
      const { colId , order } = this.sorted;
      tree.sort( { colId: colId , order: order , updateColInfo: true , key: ( node ) => this.sortValue( colId , node.data.item , node.title ) } );
    }
    Dom.show( Dom.get( "sp-items-empty" ) , nodes.length === 0 );
    Dom.show( Dom.get( "sp-tree" ) , nodes.length > 0 );
    const listing = Dom.get( "sp-listing-of" );
    const name = target.path || target.name;
    Dom.text( listing , name ? I18n.get( "sharepoint.listing_of" ).replace( "{name}" , () => name ) : "" );
    Dom.show( listing , Boolean( name ) );
    Dom.show( Dom.get( "sp-truncated" ) , result.first.truncated === true || result.more );
  },

  isPresentation( item ) {
    return !item.folder && /\.(pptx|pptm|ppsx|potx)$/i.test( item.name || "" );
  },

  // Rows are recycled as the tree scrolls, so every cell is filled afresh.
  renderRow( event ) {
    const item = event.node.data.item;
    const cells = event.renderColInfosById;
    if ( !item ) {
      Object.values( cells ).forEach( ( cell ) => Dom.swap( cell.elem ) );
      return;
    }
    const link = this.safeUrl( item.web_url );
    const label = I18n.get( "sharepoint.open_link" ).replace( "{name}" , () => item.name );
    Dom.text( cells.size.elem , item.folder && !item.size ? "" : this.humanSize( item.size ) );
    Dom.swap( cells.modified.elem , Dom.when( item.modified , "" ) );
    Dom.swap( cells.open.elem , link === "" ? null : Dom.el( "a" , {
      attrs: { href: link , target: "_blank" , rel: "noopener noreferrer" , "aria-label": label , title: label , "data-no-track": "" },
      children: [ Dom.el( "i" , { class: "bi bi-box-arrow-up-right" , attrs: { "aria-hidden": "true" } } ) ],
    } ) );
    Dom.swap( cells.actions.elem , this.isPresentation( item ) ? Dom.el( "button" , {
      class: "btn btn-sm btn-outline-secondary text-nowrap py-0",
      text: I18n.get( "sharepoint.slide_button" ),
      attrs: { type: "button" , "data-no-track": "" },
      on: { click: () => this.onSlides( item ) },
    } ) : null );
  },

  async onSlides( item ) {
    let reply;
    try {
      reply = await Api.request( "/api/sp/pptx?" + this.query( { drive_id: item.drive_id , item_id: item.item_id , account: item.account } ) );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    const lines = [];
    const nodes = reply.slides.map( ( slide ) => {
      const heading = I18n.get( "sharepoint.slide_number" ).replace( "{number}" , () => String( slide.number ) );
      lines.push( heading , ...slide.paragraphs , "" );
      return Dom.el( "div" , { class: "mb-3" , children: [
        Dom.el( "h4" , { class: "h6" , text: heading } ),
        ...slide.paragraphs.map( ( paragraph ) => Dom.el( "p" , { class: "mb-1 text-break" , text: paragraph } ) ),
      ] } );
    } );
    if ( !reply.slides.some( ( slide ) => slide.paragraphs.length > 0 ) ) {
      nodes.length = 0;
      nodes.push( Dom.el( "p" , { class: "text-body-secondary mb-0" , text: I18n.get( "sharepoint.slides_empty" ) } ) );
    }
    this.slideText = lines.join( "\n" ).trim();
    Dom.text( Dom.get( "sp-slides-heading" ) , I18n.get( "sharepoint.slides_heading" ).replace( "{name}" , () => reply.name || item.name ) );
    Dom.swap( Dom.get( "sp-slides-body" ) , ...nodes );
    Dom.show( Dom.get( "sp-slides-card" ) , true );
    Dom.reveal( Dom.get( "sp-slides-card" ) );
  },

  // The clipboard where the browser allows it, and the text selected where it
  // does not (plain http), so Ctrl+C finishes the job.
  async onCopySlides() {
    try {
      await navigator.clipboard.writeText( this.slideText );
      Dom.toast( I18n.get( "ui.copied" ) , "ok" );
    } catch ( error ) {
      const range = document.createRange();
      range.selectNodeContents( Dom.get( "sp-slides-body" ) );
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange( range );
      Dom.toast( I18n.get( "ui.copy_hint" ) , "ok" );
    }
  },

  // Shows the curl command for the listing the form describes, and copies it.
  async onCurl() {
    const params = this.params();
    if ( params.target === "" ) {
      Dom.toast( I18n.get( "sharepoint.no_target" ) , "error" );
      return;
    }
    const field = Dom.get( "sp-curl" );
    field.value = this.curlFor( params );
    Dom.show( field , true );
    try {
      await navigator.clipboard.writeText( field.value );
      Dom.toast( I18n.get( "ui.copied" ) , "ok" );
    } catch ( error ) {
      field.select();
      Dom.toast( I18n.get( "ui.copy_hint" ) , "ok" );
    }
  },
};
